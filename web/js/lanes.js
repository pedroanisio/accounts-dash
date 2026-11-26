// @ts-check
// Lanes: one column of cards per group, packed into as many columns as the page has room for.

/** @import { Account, Lane } from './types.js' */
import { openSet } from './actions.js';
import { renderCard, renderGrid } from './cards.js';
import { $, all, h, one } from './dom.js';
import { dropCard, dropLane, dropTarget, endDrag, startDrag } from './drag.js';
import { partition, sortAccounts } from './logic.js';
import { listVisible } from './selection.js';
import { foldedLanes, saveSet, state } from './store.js';

const LANE_MIN = 220;           // narrowest a lane gets, in pixels; the same number is in style.css
const LANE_GAP = 12;
const LANE_CARD = 200;          // narrowest a card gets inside a lane

/**
 * @param {Lane} lane
 * @param {'h3' | 'h4'} headingTag
 */
function renderLane(lane, headingTag) {
  const key = lane.group ? lane.group.id : 'none';
  const body = h('div', { class: lane.group ? 'lane-cards' : 'cards', hidden: foldedLanes.has(key) },
    lane.list.map((acc) => renderCard(acc, lane.group ? lane.group.id : '')));
  /** @type {HTMLButtonElement} */
  const fold = h('button', {
    type: 'button', class: 'lane-fold', 'aria-expanded': String(!foldedLanes.has(key)),
    onclick: () => {
      if (foldedLanes.has(key)) foldedLanes.delete(key); else foldedLanes.add(key);
      saveSet('lanesFolded', foldedLanes);
      body.hidden = foldedLanes.has(key);
      fold.setAttribute('aria-expanded', String(!body.hidden));
      packLanes(el.closest('.lanes'));
      listVisible();
    },
  }, lane.name);
  // A group's lane is moved by its heading.
  const head = h('div', { class: 'lane-head', draggable: lane.group ? 'true' : null },
    h(headingTag, {}, fold),
    h('span', { class: 'count' }, String(lane.list.length)),
    lane.list.length > 1 && h('button', { type: 'button', class: 'quiet', onclick: () => openSet(lane.list, lane.where) }, 'Open all'));
  /** @type {HTMLDivElement} */
  const el = h('div', { class: 'lane' + (lane.group ? '' : ' none') }, head, body);
  if (lane.group) {
    const id = lane.group.id;
    head.addEventListener('dragstart', (e) => startDrag(e, el, { kind: 'lane', id }, lane.name));
    head.addEventListener('dragend', endDrag);
    dropTarget(el, (d) => (d.kind === 'lane' ? d.id !== id : d.from !== id),
      (d, move) => { if (d.kind === 'lane') dropLane(d, id); else dropCard(d, id, move); });
  } else {
    // Dropped here, a card leaves the group whose lane it came from.
    dropTarget(el, (d) => d.kind === 'card' && Boolean(d.from),
      (d) => { if (d.kind === 'card') dropCard(d, '', false); });
  }
  return el;
}

/**
 * Lanes are packed into as many columns as fit, every column in use and as even as the order
 * allows. They read down a column, then across. CSS columns cannot do this: they fill from the
 * left and leave the last ones empty.
 * @param {Element | null} box  a .lanes element
 */
function packLanes(box) {
  if (!box) return;
  const lanes = all('.lane', box);
  const width = box.clientWidth || $('page').clientWidth;      // a folded section has no width
  const count = Math.max(1, Math.min(lanes.length, Math.floor((width + LANE_GAP) / (LANE_MIN + LANE_GAP))));
  // A lane's height in card rows, plus its heading. A wide lane sets its cards side by side.
  const inside = (width - LANE_GAP * (count - 1)) / count - 18;
  const perRow = Math.max(1, Math.floor((inside + 6) / (LANE_CARD + 6)));
  const sizes = partition(lanes.map((lane) => {
    const body = one('.lane-cards', lane);
    return 0.6 + (body.hidden ? 0 : Math.ceil(body.children.length / perRow));
  }), count);
  if ([...box.children].map((col) => col.children.length).join() === sizes.join()) return;
  const active = document.activeElement;
  box.replaceChildren(...sizes.map((size) => h('div', { class: 'lane-col' }, lanes.splice(0, size))));
  // Moving an element drops its focus.
  if (active instanceof HTMLElement && box.contains(active)) active.focus({ preventScroll: true });
}

export function packAllLanes() {
  for (const box of document.querySelectorAll('.lanes')) packLanes(box);
}

/**
 * One lane per group, in the order you gave them, packed into columns. Under them, across
 * the page, the accounts that are in no group. An account in several groups is in each lane.
 * @param {Account[]} items
 * @param {'h3' | 'h4'} headingTag
 */
export function renderLanes(items, headingTag) {
  const sorted = sortAccounts(items);
  /** @type {Lane[]} */
  const lanes = state.groups
    .map((group) => ({ group, name: group.name, where: `in ${group.name}`, list: sorted.filter((a) => a.groups.includes(group.id)) }))
    .filter((lane) => lane.list.length);
  const known = new Set(state.groups.map((g) => g.id));
  const rest = sorted.filter((a) => !a.groups.some((id) => known.has(id)));
  if (!lanes.length) return renderGrid(rest);        // nothing here is grouped: no lanes to draw
  return h('div', { class: 'lane-area' },
    // one column to start with; packAllLanes spreads them once the page knows its width
    h('div', { class: 'lanes' }, h('div', { class: 'lane-col' }, lanes.map((lane) => renderLane(lane, headingTag)))),
    rest.length > 0 && renderLane({ name: 'No group', where: 'in no group', list: rest }, headingTag));
}
