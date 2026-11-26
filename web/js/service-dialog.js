// @ts-check
// The dialog that adds or edits a service of your own.

/** @import { Service } from './types.js' */
import { refresh, showPage } from './actions.js';
import { api } from './api.js';
import { $, showError } from './dom.js';
import { svcKey } from './logic.js';
import { showFieldIcon } from './service-icons.js';
import { state } from './store.js';

/** The service being edited, null for a new one. @type {string | null | undefined} */
let editingServiceId = null;

const nameField = () => $('service-name', HTMLInputElement);
const urlField = () => $('service-url', HTMLInputElement);

/**
 * @param {Service | null} service  the service to edit, null to add one
 * @param {{ name?: string, url?: string }} [preset]  what a new one starts with
 */
export function openServiceDialog(service, preset) {
  const start = service || preset || {};
  editingServiceId = service ? service.id : null;
  $('dlg-service-title').textContent = service ? 'Edit service' : 'New service';
  nameField().value = start.name || '';
  urlField().value = start.url || '';
  $('btn-service-delete').hidden = !service;
  $('service-error').hidden = true;
  showServiceNameIcon();
  $('dlg-service', HTMLDialogElement).showModal();
  nameField().focus();
}

function showServiceNameIcon() {
  showFieldIcon('service-name-icon', nameField().value, urlField().value);
}

/** @param {Event} e */
async function saveService(e) {
  e.preventDefault();
  const body = { name: nameField().value, url: urlField().value };
  try {
    /** @type {{ service: Service }} */
    const res = editingServiceId
      ? await api('PUT', `/api/services/${editingServiceId}`, body)
      : await api('POST', '/api/services', body);
    $('dlg-service', HTMLDialogElement).close();
    await showPage('service', svcKey(res.service.name));
  } catch (err) {
    showError('service-error', err);
  }
}

async function deleteService() {
  const service = state.services.find((s) => s.id === editingServiceId);
  if (!service || !confirm(`Remove “${service.name}” from your services? Accounts that use it are kept.`)) return;
  try {
    await api('DELETE', `/api/services/${editingServiceId}`);
    $('dlg-service', HTMLDialogElement).close();
    await refresh();
  } catch (err) {
    showError('service-error', err);
  }
}

/** Connect the dialog's fields and buttons. Called once, when the page starts. */
export function wireServiceDialog() {
  nameField().addEventListener('input', showServiceNameIcon);
  urlField().addEventListener('input', showServiceNameIcon);
  $('form-service').addEventListener('submit', saveService);
  $('btn-service-delete').addEventListener('click', deleteService);
}
