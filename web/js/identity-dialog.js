// @ts-check
// The dialog that gives an identity a short name.

import { refresh } from './actions.js';
import { api } from './api.js';
import { $, showError } from './dom.js';
import { profileOf } from './store.js';

let editingIdentity = '';

/** @param {string} dir  the identity's Chrome profile */
export function openIdentityDialog(dir) {
  const p = profileOf(dir);
  if (!p) return;
  editingIdentity = dir;
  $('identity-who').textContent = p.email || p.name;
  $('identity-name', HTMLInputElement).value = p.nick || '';
  $('identity-error').hidden = true;
  $('dlg-identity', HTMLDialogElement).showModal();
  $('identity-name', HTMLInputElement).select();
}

/** @param {Event} e */
async function saveIdentity(e) {
  e.preventDefault();
  try {
    await api('POST', '/api/identity', { profile: editingIdentity, name: $('identity-name', HTMLInputElement).value });
    $('dlg-identity', HTMLDialogElement).close();
    await refresh();
  } catch (err) {
    showError('identity-error', err);
  }
}

/** Connect the dialog's button. Called once, when the page starts. */
export function wireIdentityDialog() {
  $('form-identity').addEventListener('submit', saveIdentity);
}
