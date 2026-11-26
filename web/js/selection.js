// @ts-check
// Which of the accounts on screen the arrow keys are on.

import { $, all } from './dom.js';
import { view } from './store.js';

/** @type {HTMLElement[]} */
let visibleEls = [];
/** @type {string[]} */
let visibleIds = [];

/** The ids of the accounts on screen, in reading order. An account can be there twice. */
export function visibleAccounts() {
  return visibleIds;
}

/** Look again at which accounts are on screen: the ones the arrow keys step through. */
export function listVisible() {
  visibleEls = all('[data-id]', $('page'))
    .filter((el) => !el.closest('details:not([open]), [hidden]'));
  visibleIds = visibleEls.map((el) => el.dataset.id ?? '');
  view.selected = Math.min(view.selected, Math.max(0, visibleIds.length - 1));
  markSelected(false);
}

/**
 * Show which account is selected, once the keys or the search are in use.
 * @param {boolean} scroll  bring it into view
 */
export function markSelected(scroll) {
  const showSelection = view.query || view.navigated;
  for (const el of all('[data-id]', $('page'))) {
    const on = showSelection && el === visibleEls[view.selected];   // an account can be on screen twice
    el.classList.toggle('selected', Boolean(on));
    if (on && scroll) el.scrollIntoView({ block: 'nearest' });
  }
}
