// @ts-check
// Where the page starts. The parts are in js/; this file connects them to the page's own
// buttons and keys, then loads the data. icons.js runs before it and brings the brand icons.

import { openAccountDialog, wireAccountDialog } from './js/account-dialog.js';
import { openAccount, refresh } from './js/actions.js';
import { openDiscoverDialog, wireDiscoverDialog } from './js/discover-dialog.js';
import { $, all, one, toast } from './js/dom.js';
import { endDrag } from './js/drag.js';
import { wireGroupDialog } from './js/group-dialog.js';
import { wireIdentityDialog } from './js/identity-dialog.js';
import { openImportDialog, wireImportDialog } from './js/import-dialog.js';
import { packAllLanes } from './js/lanes.js';
import { render } from './js/page.js';
import { markSelected, visibleAccounts } from './js/selection.js';
import { wireServiceDialog } from './js/service-dialog.js';
import { setRenderer, view } from './js/store.js';
import { wireTagDialog } from './js/tag-dialog.js';

setRenderer(render);

const search = $('search', HTMLInputElement);
search.addEventListener('input', () => {
  view.query = search.value.trim();
  view.selected = 0;
  view.navigated = false;
  render();
});
$('btn-add').addEventListener('click', () => openAccountDialog(null));
$('btn-discover').addEventListener('click', openDiscoverDialog);
$('btn-import').addEventListener('click', openImportDialog);
$('btn-export').addEventListener('click', () => toast('Export file downloaded. It is plain text, not encrypted.'));

wireAccountDialog();
wireGroupDialog();
wireServiceDialog();
wireTagDialog();
wireIdentityDialog();
wireDiscoverDialog();
wireImportDialog();

// A rejected save shows its reason until the form is changed.
for (const id of ['form-account', 'form-group', 'form-service', 'form-tag', 'form-identity']) {
  const form = $(id);
  form.addEventListener('input', () => { one('.form-error', form).hidden = true; });
}
for (const b of all('[data-close]')) {
  b.addEventListener('click', () => b.closest('dialog')?.close());
}

document.addEventListener('keydown', (e) => {
  if (document.querySelector('dialog[open]')) return;
  const ids = visibleAccounts();
  const inSearch = document.activeElement === search;
  const tag = document.activeElement?.tagName ?? '';
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    if (!ids.length) return;
    e.preventDefault();
    if (!inSearch) search.focus();
    if (view.query || view.navigated) {
      view.selected = (view.selected + (e.key === 'ArrowDown' ? 1 : -1) + ids.length) % ids.length;
    }
    view.navigated = true;
    markSelected(true);
  } else if (e.key === 'Enter' && inSearch) {
    e.preventDefault();
    if (ids.length && (view.query || view.navigated)) openAccount(ids[view.selected], e.shiftKey);
  } else if (e.key === 'Escape') {
    search.value = '';
    view.query = '';
    view.selected = 0;
    view.navigated = false;
    render();
    search.focus();
  } else if (!inSearch && !['BUTTON', 'INPUT', 'SELECT', 'TEXTAREA', 'SUMMARY'].includes(tag)
      && !e.ctrlKey && !e.metaKey && !e.altKey && (e.key === '/' || e.key.length === 1)) {
    if (e.key === '/') e.preventDefault();
    search.focus();
  }
});

// A drag that ends anywhere, on a target or not, is over.
document.addEventListener('dragend', endDrag);
window.addEventListener('focus', refresh);
window.addEventListener('resize', packAllLanes);
refresh();
