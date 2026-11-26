// @ts-check
// The dialog that makes or edits a group: its name, its lane's place, its accounts.

/** @import { Group } from './types.js' */
import { refresh, saveGroupOrder } from './actions.js';
import { api } from './api.js';
import { $, h, showError, ticked } from './dom.js';
import { isProd, projectNames, sortAccounts, titleOf } from './logic.js';
import { serviceIcon } from './service-icons.js';
import { groupOf, identityText, saveNav, state, view } from './store.js';

/** The group being edited, null for a new one. @type {string | null} */
let editingGroupId = null;

/** @param {Group | null | undefined} group  the group to edit; none to make one */
export function openGroupDialog(group) {
  editingGroupId = group ? group.id : null;
  $('dlg-group-title').textContent = group ? 'Edit group' : 'New group';
  $('group-name', HTMLInputElement).value = group ? group.name : '';
  $('btn-group-delete').hidden = !group;
  $('group-error').hidden = true;

  // Where its lane goes, for when dragging the lane is not an option.
  const others = state.groups.filter((g) => !group || g.id !== group.id);
  $('group-position-field').hidden = !group || !others.length;
  $('group-position').replaceChildren(
    h('option', { value: '0' }, 'First'),
    ...others.map((g, i) => h('option', { value: String(i + 1) }, `After ${g.name}`)));
  $('group-position', HTMLSelectElement).value = String(group ? state.groups.indexOf(group) : others.length);

  const list = $('group-accounts');
  list.replaceChildren();
  for (const project of projectNames(state.accounts)) {
    list.append(h('h3', {}, project || 'No project'));
    for (const acc of sortAccounts(state.accounts.filter((a) => a.project === project))) {
      list.append(h('label', {},
        h('input', { type: 'checkbox', value: acc.id, checked: Boolean(group) && acc.groups.includes(group ? group.id : '') }),
        h('span', { class: 'svc' }, serviceIcon(acc.service, acc.url), titleOf(acc),
          acc.env && h('span', { class: 'badge' + (isProd(acc.env) ? ' prod' : '') }, acc.env)),
        h('span', { class: 'stat' }, identityText(acc.profile))));
    }
  }
  if (!state.accounts.length) {
    list.append(h('div', { class: 'none' }, 'No accounts registered yet. You can fill the group later.'));
  }
  $('dlg-group', HTMLDialogElement).showModal();
  $('group-name').focus();
}

/** @param {Event} e */
async function saveGroup(e) {
  e.preventDefault();
  const body = {
    name: $('group-name', HTMLInputElement).value,
    accounts: ticked($('group-accounts')).map((box) => box.value),
  };
  try {
    /** @type {{ group: Group }} */
    const res = editingGroupId
      ? await api('PUT', `/api/groups/${editingGroupId}`, body)
      : await api('POST', '/api/groups', body);
    const ids = state.groups.map((g) => g.id);
    const position = Number($('group-position', HTMLSelectElement).value);
    if (editingGroupId && ids.indexOf(editingGroupId) !== position) {
      const rest = ids.filter((id) => id !== editingGroupId);
      rest.splice(position, 0, editingGroupId);
      await saveGroupOrder(rest);
    }
    $('dlg-group', HTMLDialogElement).close();
    $('search', HTMLInputElement).value = '';
    view.query = '';
    view.nav = { kind: 'group', key: res.group.id };
    saveNav();
    await refresh();
  } catch (err) {
    showError('group-error', err);
  }
}

async function deleteGroup() {
  const group = groupOf(editingGroupId);
  if (!group || !confirm(`Delete the group “${group.name}”? Its accounts stay in the registry.`)) return;
  try {
    await api('DELETE', `/api/groups/${editingGroupId}`);
    $('dlg-group', HTMLDialogElement).close();
    await refresh();
  } catch (err) {
    showError('group-error', err);
  }
}

/** Connect the dialog's buttons. Called once, when the page starts. */
export function wireGroupDialog() {
  $('form-group').addEventListener('submit', saveGroup);
  $('btn-group-delete').addEventListener('click', deleteGroup);
}
