// @ts-check
// The dialog that brings an exported file back in: choose it, see what it would do, do it.

/** @import { ImportReport } from './types.js' */
import { refresh } from './actions.js';
import { api } from './api.js';
import { $, h, showError, toast } from './dom.js';
import { plural } from './logic.js';
import { state } from './store.js';

/** The parsed contents of the chosen file. @type {unknown} */
let importData = null;
/** Counts the previews asked for: only the answer to the latest one is shown. */
let importCheck = 0;

const form = () => $('form-import', HTMLFormElement);
const runButton = () => $('btn-import-run', HTMLButtonElement);

/** The two “merge or replace” choices. */
function modeRadios() {
  const radios = form().elements.namedItem('mode');
  if (!(radios instanceof RadioNodeList)) throw new Error('The form “form-import” has no “mode” choices.');
  return radios;
}

/** Whether the file replaces what is here, instead of adding to it. */
function importMode() {
  return modeRadios().value === 'replace';
}

export function openImportDialog() {
  form().reset();
  importData = null;
  importCheck += 1;
  $('import-summary').hidden = true;
  $('import-error').hidden = true;
  runButton().disabled = true;
  $('dlg-import', HTMLDialogElement).showModal();
}

/** @param {ImportReport} report */
function importSummary(report) {
  const { accounts, groups, services, removed } = report;
  const names = report.identities || { added: 0, existing: 0 };
  const lines = [];
  if (removed && (removed.accounts || removed.groups || removed.services)) {
    lines.push(h('p', { class: 'warn' },
      `Removes what is here now: ${plural(removed.accounts, 'account', 'accounts')}, `
      + `${plural(removed.groups, 'group', 'groups')} and ${plural(removed.services, 'service', 'services')}. `
      + 'A copy is saved first.'));
  }
  lines.push(h('p', {}, h('b', {}, `${plural(accounts.added, 'account', 'accounts')} to add`),
    accounts.duplicates ? `, ${accounts.duplicates} already here` : '',
    accounts.skipped.length ? `, ${accounts.skipped.length} cannot be imported` : '', '.'));
  if (accounts.skipped.length) {
    lines.push(h('ul', {}, accounts.skipped.map((item) => h('li', {}, h('b', {}, item.title), ` — ${item.reason}`))));
  }
  lines.push(h('p', {},
    `${plural(groups.added, 'group', 'groups')} to add`, groups.existing ? `, ${groups.existing} already here` : '',
    `. ${plural(services.added, 'service', 'services')} to add`,
    services.existing ? `, ${services.existing} already here or built in` : '', '.'));
  if (names.added || names.existing) {
    lines.push(h('p', {}, `${plural(names.added, 'short name', 'short names')} for identities to add`,
      names.existing ? `, ${names.existing} already set here` : '', '.'));
  }
  return lines;
}

/** Ask the server what the import would do, without changing anything. */
async function previewImport() {
  const check = ++importCheck;
  runButton().disabled = true;
  $('import-summary').hidden = true;
  $('import-error').hidden = true;
  if (!importData) return;
  try {
    /** @type {{ report: ImportReport }} */
    const { report } = await api('POST', '/api/import', { data: importData, replace: importMode(), dry_run: true });
    if (check !== importCheck) return;
    $('import-summary').replaceChildren(...importSummary(report));
    $('import-summary').hidden = false;
    const changes = report.accounts.added + report.groups.added + report.services.added
      + (report.identities?.added || 0);
    runButton().disabled = !changes && !importMode();
  } catch (err) {
    if (check === importCheck) showError('import-error', err);
  }
}

async function chooseImportFile() {
  const { files } = $('import-file', HTMLInputElement);
  const file = files && files[0];
  importData = null;
  if (file) {
    try {
      if (file.size > 2000000) throw new Error('This file is larger than 2 MB.');
      let text;
      try {
        text = await file.text();
      } catch {
        throw new Error('This file could not be read.');
      }
      try {
        importData = JSON.parse(text);
      } catch {
        throw new Error('This file is not valid JSON.');
      }
    } catch (err) {
      importCheck += 1;
      $('import-summary').hidden = true;
      runButton().disabled = true;
      return showError('import-error', err);
    }
  }
  return previewImport();
}

/** @param {Event} e */
async function runImport(e) {
  e.preventDefault();
  if (!importData) return;
  const replace = importMode();
  const here = state.accounts.length + state.groups.length + state.services.filter((s) => s.id).length;
  if (replace && here && !confirm('Replace everything here with the contents of this file? A copy of what is here now is saved first.')) return;
  try {
    /** @type {{ report: ImportReport }} */
    const { report } = await api('POST', '/api/import', { data: importData, replace });
    $('dlg-import', HTMLDialogElement).close();
    await refresh();
    const copy = report.backup ? ` The previous registry is in ${report.backup.split('/').pop()}.` : '';
    toast(`Imported ${plural(report.accounts.added, 'account', 'accounts')}, `
      + `${plural(report.groups.added, 'group', 'groups')} and ${plural(report.services.added, 'service', 'services')}.${copy}`);
  } catch (err) {
    showError('import-error', err);
  }
}

/** Connect the dialog's fields and button. Called once, when the page starts. */
export function wireImportDialog() {
  $('import-file').addEventListener('change', chooseImportFile);
  for (const radio of modeRadios()) radio.addEventListener('change', previewImport);
  form().addEventListener('submit', runImport);
}
