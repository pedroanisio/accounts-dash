// @ts-check
// How one account is drawn: as a card on a page, as a row in the search results.

/** @import { Account } from './types.js' */
import { openAccountDialog } from './account-dialog.js';
import { openAccount } from './actions.js';
import { h } from './dom.js';
import { endDrag, startDrag } from './drag.js';
import { ago, isProd, sortAccounts, titleOf } from './logic.js';
import { serviceIcon } from './service-icons.js';
import { colorOf, groupOf, identityText, profileOf, state, view } from './store.js';

/** An identity's colour and name. @param {string} dir */
export function identChip(dir) {
  return h('span', { class: 'ident' + (profileOf(dir) ? '' : ' warn') },
    h('span', { class: 'dot', color: colorOf(dir) }), identityText(dir));
}

/**
 * @param {Account} acc
 * @param {string | null} from  the lane the card is in: a group id, '' for “No group”,
 *   null outside the lanes
 */
export function renderCard(acc, from) {
  const card = h('div', {
    class: 'card' + (isProd(acc.env) ? ' prod' : ''), 'data-id': acc.id, color: colorOf(acc.profile),
    draggable: state.groups.length ? 'true' : null,
  },
    h('button', {
      type: 'button', class: 'card-open',
      onclick: (e) => openAccount(acc.id, e.shiftKey),
    },
      h('span', { class: 'card-top' },
        h('span', { class: 'card-title' },
          serviceIcon(acc.service, acc.url), h('strong', {}, acc.service), acc.label && ` · ${acc.label}`,
          acc.env && [' ', h('span', { class: 'badge' + (isProd(acc.env) ? ' prod' : '') }, acc.env)]),
        // Whose account it is comes right after what it is. The stripe carries the same identity.
        view.nav.kind !== 'identity' && [' ', h('span', { class: 'card-who' + (profileOf(acc.profile) ? '' : ' warn') },
          identityText(acc.profile))]),
      h('span', { class: 'card-meta' },
        h('span', { class: 'when' }, ago(acc.last_opened)),
        acc.tags.map((tag) => h('span', { class: 'tag' }, `#${tag}`)))),
    h('button', {
      type: 'button', class: 'card-edit', 'aria-label': `Edit ${titleOf(acc)}`,
      onclick: () => openAccountDialog(acc),
    }, 'Edit'));
  card.addEventListener('dragstart', (e) => startDrag(e, card, { kind: 'card', id: acc.id, from }, titleOf(acc)));
  card.addEventListener('dragend', endDrag);
  return card;
}

/** Cards side by side, in the usual order. @param {Account[]} items */
export function renderGrid(items) {
  return h('div', { class: 'cards' }, sortAccounts(items).map((acc) => renderCard(acc, null)));
}

/** A search result: one account with everything known about it. @param {Account} acc */
export function renderRow(acc) {
  const line2 = [identChip(acc.profile)];
  if (acc.project) line2.push(h('span', { class: 'chip' }, acc.project));
  for (const id of acc.groups) {
    const group = groupOf(id);
    if (group) line2.push(h('span', { class: 'chip group' }, group.name));
  }
  for (const tag of acc.tags) line2.push(h('span', { class: 'chip tag' }, `#${tag}`));
  line2.push(h('span', {}, acc.login ? `Sign-in: ${acc.login}` : 'Google sign-in'));
  if (acc.notes) line2.push(h('span', {}, acc.notes));

  return h('div', {
    class: 'row', 'data-id': acc.id, color: colorOf(acc.profile),
    onclick: (e) => openAccount(acc.id, e.shiftKey),
  },
    serviceIcon(acc.service, acc.url, 'lg'),
    h('div', { class: 'main' },
      h('div', { class: 'line1' },
        h('span', { class: 'service' }, acc.service),
        acc.label && h('span', { class: 'label' }, acc.label),
        acc.env && h('span', { class: 'badge' + (isProd(acc.env) ? ' prod' : '') }, acc.env)),
      h('div', { class: 'line2' }, line2)),
    h('span', { class: 'when', title: 'Last time it was opened from here. This does not tell whether you are still signed in.' },
      ago(acc.last_opened)),
    h('button', {
      type: 'button', class: 'edit',
      onclick: (e) => { e.stopPropagation(); openAccountDialog(acc); },
    }, 'Edit'));
}
