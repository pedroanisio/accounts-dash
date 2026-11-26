// @ts-check
// The dialog that adds or edits an account, with its three pickers.

/** @import { Account, ComboItem, ComboItems } from './types.js' */
import { refresh } from './actions.js';
import { api } from './api.js';
import { makeCombo } from './combo.js';
import { $, field, h, showError, ticked } from './dom.js';
import { ENV_ORDER, hostOf, matchRank, parseTags, plural, projectNames, svcKey, tagNames, titleOf } from './logic.js';
import { serviceIcon, showFieldIcon } from './service-icons.js';
import {
  countBy, identityLong, pageAccounts, profileOf, serviceEntries, serviceOf, serviceUrl, state, view,
} from './store.js';

const TEXT_FIELDS = /** @type {const} */ (['service', 'label', 'project', 'env', 'url', 'via', 'switch_to', 'login', 'notes']);
const SAVED_FIELDS = ['service', 'label', 'project', 'env', 'profile', 'url', 'via', 'switch_to', 'login', 'notes'];

/** The account being edited, null for a new one. @type {string | null} */
let editingId = null;
/** The address the dialog filled in by itself, which another service may replace. */
let presetUrl = '';
/** The Service field's picker, once wired. @type {{ open: (all: boolean) => void } | null} */
let serviceCombo = null;

const form = () => $('form-account', HTMLFormElement);
/** One of the form's one-line fields. @param {'service' | 'project' | 'env' | 'url' | 'tags'} name */
const text = (name) => field(form(), name, HTMLInputElement);

/** @param {Account | null} acc  the account to edit, null to add one */
export function openAccountDialog(acc) {
  const here = view.query ? { kind: 'all', key: '' } : view.nav;   // a new account starts on the page you are on
  editingId = acc ? acc.id : null;
  presetUrl = '';
  $('dlg-account-title').textContent = acc ? 'Edit account' : 'Add account';
  $('btn-delete').hidden = !acc;
  $('account-error').hidden = true;

  const select = field(form(), 'profile', HTMLSelectElement);
  select.replaceChildren(...state.profiles.map((p) =>
    h('option', { value: p.dir },
      p.nick ? identityLong(p.dir) : p.email && p.name !== p.email ? `${p.email} — ${p.name}` : p.email || p.name)));
  if (acc && !profileOf(acc.profile)) {
    select.prepend(h('option', { value: '', disabled: true }, `Missing profile “${acc.profile}”`));
  }

  for (const name of TEXT_FIELDS) {
    field(form(), name).value = acc ? acc[name] || '' : '';
  }
  if (!acc && here.kind === 'project') text('project').value = here.key;
  if (!acc && here.kind === 'service') {
    const known = serviceOf(here.key);
    text('service').value = known ? known.name : pageAccounts()[0]?.service || '';
    if (known) { text('url').value = known.url; presetUrl = known.url; }
  }
  text('tags').value = acc ? acc.tags.join(', ') : here.kind === 'tag' ? here.key : '';
  const usedTags = tagNames(state.accounts);
  $('tag-picks').hidden = !usedTags.length;
  $('tag-picks').replaceChildren(...usedTags.map((tag) => h('button', {
    type: 'button', class: 'pick', 'data-tag': tag, onclick: () => toggleTag(tag),
  }, `#${tag}`)));
  syncTagPicks();
  if (acc) select.value = profileOf(acc.profile) ? acc.profile : '';
  else select.value = here.kind === 'identity' && profileOf(here.key) ? here.key : state.profiles[0]?.dir || '';

  $('account-groups').hidden = !state.groups.length;
  $('account-groups-list').replaceChildren(...state.groups.map((g) => h('label', {},
    h('input', {
      type: 'checkbox', value: g.id,
      checked: acc ? acc.groups.includes(g.id) : here.kind === 'group' && here.key === g.id,
    }),
    g.name)));

  showFieldIcon('account-service-icon', text('service').value, text('url').value);
  $('dlg-account', HTMLDialogElement).showModal();
  text('service').focus();
  // A new account starts with the list of services to choose from.
  if (!text('service').value && serviceCombo) serviceCombo.open(true);
}

// The buttons under the Tags field add or remove a tag that is already in use.
/** @param {string} tag */
function toggleTag(tag) {
  const input = text('tags');
  const now = parseTags(input.value);
  input.value = (now.includes(tag) ? now.filter((t) => t !== tag) : [...now, tag]).join(', ');
  syncTagPicks();
}
function syncTagPicks() {
  const chosen = parseTags(text('tags').value);
  for (const b of $('tag-picks').children) {
    b.setAttribute('aria-pressed', String(chosen.includes(b.getAttribute('data-tag') ?? '')));
  }
}

/** Typing a known service's name fills in its address, unless you typed an address yourself. */
function fillPresetUrl() {
  const name = text('service').value.trim().toLowerCase();
  const preset = state.services.find((s) => s.name.toLowerCase() === name);
  const url = text('url');
  if (preset && (!url.value || url.value === presetUrl)) {
    url.value = preset.url;
    presetUrl = preset.url;
  }
  showFieldIcon('account-service-icon', text('service').value, url.value);
}

// ── What the pickers suggest ────────────────────────────────────────────

/**
 * @param {string} q
 * @returns {ComboItems}
 */
function serviceOptions(q) {
  const used = countBy((a) => svcKey(a.service));
  const all = state.services.map((s) => ({ name: s.name, url: s.url }));
  // Names typed on an account that are not in the service list can be chosen again too.
  for (const entry of serviceEntries()) {
    if (!serviceOf(entry.key)) all.push({ name: entry.name, url: serviceUrl(entry.key) });
  }
  /** @type {(ComboItem & { n: number })[]} */
  const items = [];
  for (const s of all) {
    const n = used.get(svcKey(s.name)) || 0;
    const host = hostOf(s.url);
    let rank = 0;
    if (q) {
      rank = matchRank(s.name, q);
      if (rank < 0 && q.length > 2 && host.includes(q)) rank = 4;
      if (rank < 0) continue;
    }
    items.push({
      value: s.name, rank, n,
      group: q || !used.size ? '' : n ? 'In use' : 'All services',
      kids: [serviceIcon(s.name, s.url), h('span', { class: 'name' }, s.name),
        h('span', { class: 'meta' }, n ? plural(n, 'account', 'accounts') : host)],
    });
  }
  items.sort((a, b) => (q ? a.rank - b.rank || b.n - a.n : Number(b.n > 0) - Number(a.n > 0))
    || a.value.localeCompare(b.value));
  return { items, note: 'Not in the list. The name will be saved as typed.' };
}

/**
 * @param {string[]} values
 * @param {Map<string, number>} counts  how many accounts have each value
 * @param {string} q
 * @returns {ComboItems}
 */
function textOptions(values, counts, q) {
  /** @type {ComboItem[]} */
  const items = [];
  for (const value of values) {
    const rank = q ? matchRank(value, q) : 0;
    if (rank < 0) continue;
    const n = counts.get(value) || 0;
    items.push({ value, rank, kids: [h('span', { class: 'name' }, value),
      n > 0 && h('span', { class: 'meta' }, plural(n, 'account', 'accounts'))] });
  }
  return { items: items.sort((a, b) => a.rank - b.rank) };
}
/** @param {string} q */
function projectOptions(q) {
  return textOptions(projectNames(state.accounts).filter(Boolean), countBy((a) => a.project), q);
}
/** @param {string} q */
function envOptions(q) {
  const used = countBy((a) => a.env);
  const names = [...ENV_ORDER, ...[...used.keys()].filter((env) => env && !ENV_ORDER.includes(env)).sort()];
  return textOptions(names, used, q);
}

// ── Saving ──────────────────────────────────────────────────────────────

/** @param {Event} e */
async function saveAccount(e) {
  e.preventDefault();
  /** @type {Record<string, string | string[]>} */
  const body = {};
  for (const name of SAVED_FIELDS) body[name] = field(form(), name).value;
  body.groups = ticked($('account-groups-list')).map((box) => box.value);
  body.tags = parseTags(text('tags').value);
  try {
    if (editingId) await api('PUT', `/api/accounts/${editingId}`, body);
    else await api('POST', '/api/accounts', body);
    $('dlg-account', HTMLDialogElement).close();
    await refresh();
  } catch (err) {
    showError('account-error', err);
  }
}

async function deleteAccount() {
  const acc = state.accounts.find((a) => a.id === editingId);
  if (!acc || !confirm(`Delete ${titleOf(acc)} from the registry? The account itself is not affected.`)) return;
  try {
    await api('DELETE', `/api/accounts/${editingId}`);
    $('dlg-account', HTMLDialogElement).close();
    await refresh();
  } catch (err) {
    showError('account-error', err);
  }
}

/** Connect the dialog's fields and buttons. Called once, when the page starts. */
export function wireAccountDialog() {
  form().addEventListener('submit', saveAccount);
  text('service').addEventListener('input', fillPresetUrl);
  text('url').addEventListener('input', () => {
    showFieldIcon('account-service-icon', text('service').value, text('url').value);
  });
  serviceCombo = makeCombo(text('service'), serviceOptions, fillPresetUrl);
  makeCombo(text('project'), projectOptions);
  makeCombo(text('env'), envOptions);
  $('btn-delete').addEventListener('click', deleteAccount);
  text('tags').addEventListener('input', syncTagPicks);
}
