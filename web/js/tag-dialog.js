// @ts-check
// The dialog that renames a tag or takes it off every account.

import { refresh, showPage } from './actions.js';
import { api } from './api.js';
import { $, showError } from './dom.js';
import { plural } from './logic.js';
import { state } from './store.js';

let editingTag = '';

/** @param {string} tag */
export function openTagDialog(tag) {
  editingTag = tag;
  $('tag-name', HTMLInputElement).value = tag;
  $('tag-error').hidden = true;
  $('dlg-tag', HTMLDialogElement).showModal();
  $('tag-name', HTMLInputElement).select();
}

/** @param {Event} e */
async function saveTag(e) {
  e.preventDefault();
  try {
    /** @type {{ tag: string }} */
    const res = await api('POST', '/api/tags/rename', { from: editingTag, to: $('tag-name', HTMLInputElement).value });
    $('dlg-tag', HTMLDialogElement).close();
    await showPage('tag', res.tag);
  } catch (err) {
    showError('tag-error', err);
  }
}

async function removeTag() {
  const n = state.accounts.filter((a) => a.tags.includes(editingTag)).length;
  if (!confirm(`Remove the tag “${editingTag}” from ${plural(n, 'account', 'accounts')}? The accounts are kept.`)) return;
  try {
    await api('POST', '/api/tags/remove', { name: editingTag });
    $('dlg-tag', HTMLDialogElement).close();
    await refresh();
  } catch (err) {
    showError('tag-error', err);
  }
}

/** Connect the dialog's buttons. Called once, when the page starts. */
export function wireTagDialog() {
  $('form-tag').addEventListener('submit', saveTag);
  $('btn-tag-remove').addEventListener('click', removeTag);
}
