// @ts-check
// The dialog that suggests accounts from what each identity visits in Chrome.

/** @import { Discovery } from './types.js' */
import { refresh } from './actions.js';
import { api } from './api.js';
import { $, h, showError, ticked, toast } from './dom.js';
import { daysAgo, plural } from './logic.js';
import { serviceIcon } from './service-icons.js';
import { colorOf, identityLong, identityText, state } from './store.js';

const addButton = () => $('btn-discover-add', HTMLButtonElement);

export async function openDiscoverDialog() {
  const list = $('discover-list');
  const err = $('discover-error');
  err.hidden = true;
  list.replaceChildren(h('div', { class: 'none' }, 'Reading Chrome history…'));
  addButton().disabled = true;
  $('dlg-discover', HTMLDialogElement).showModal();
  /** @type {Discovery} */
  let result;
  try {
    result = await api('POST', '/api/discover');
  } catch (e) {
    list.replaceChildren();
    showError('discover-error', e);
    return;
  }
  list.replaceChildren();
  const recent = Date.now() / 1000 - 90 * 86400;
  for (const p of state.profiles) {
    const items = result.suggestions.filter((s) => s.profile === p.dir);
    if (!items.length) continue;
    list.append(h('h3', {}, h('span', { class: 'dot', color: colorOf(p.dir) }), identityLong(p.dir)));
    for (const s of items) {
      // One of several addresses of a service (a site, a channel) shows which one it is.
      list.append(h('label', { title: s.url },
        h('input', {
          type: 'checkbox', checked: s.visits >= 10 && s.last_visit >= recent,
          'data-profile': s.profile, 'data-service': s.service, 'data-url': s.url, 'data-via': s.via, 'data-label': s.label,
        }),
        h('span', { class: 'svc' }, serviceIcon(s.service, s.url), s.service,
          s.label ? h('span', { class: 'which' }, s.label) : null),
        h('span', { class: 'stat' }, `${s.visits} visits · last ${daysAgo(s.last_visit)}`)));
    }
  }
  if (!list.children.length) {
    list.append(h('div', { class: 'none' }, 'Nothing new to suggest.'));
  } else {
    addButton().disabled = false;
  }
  if (result.skipped.length) {
    err.textContent = `Could not read history for: ${result.skipped.map((s) => identityText(s.profile)).join(', ')}.`;
    err.hidden = false;
  }
}

/** @param {Event} e */
async function addDiscovered(e) {
  e.preventDefault();
  const picked = ticked($('discover-list')).map((box) => ({
    service: box.dataset.service, profile: box.dataset.profile, url: box.dataset.url, via: box.dataset.via || '',
    label: box.dataset.label || '', project: '', env: '', login: '', notes: '',
  }));
  if (!picked.length) { $('dlg-discover', HTMLDialogElement).close(); return; }
  try {
    await api('POST', '/api/accounts', { accounts: picked });
    $('dlg-discover', HTMLDialogElement).close();
    await refresh();
    toast(`Added ${plural(picked.length, 'account', 'accounts')}. Edit each one to set its project, environment and groups.`);
  } catch (err) {
    showError('discover-error', err);
  }
}

/** Connect the dialog's button. Called once, when the page starts. */
export function wireDiscoverDialog() {
  $('form-discover').addEventListener('submit', addDiscovered);
}
