// @ts-check
// Dragging cards onto groups and lanes into a new order.

/** @import { CardDrag, Drag, LaneDrag } from './types.js' */
import { refresh, saveGroupOrder } from './actions.js';
import { api } from './api.js';
import { reason, toast } from './dom.js';
import { titleOf } from './logic.js';
import { groupOf, redraw, state, view } from './store.js';

/** Where the dragged thing would land, marked on screen. @type {HTMLElement | null} */
let dropEl = null;

/**
 * @param {DragEvent} e
 * @param {HTMLElement} el  what is shown as being dragged
 * @param {Drag} what
 * @param {string} text     what a drop outside the page receives
 */
export function startDrag(e, el, what, text) {
  e.stopPropagation();
  view.drag = what;
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = what.kind === 'card' ? 'copyMove' : 'move';
    e.dataTransfer.setData('text/plain', text);
  }
  el.classList.add('dragging');
}

/** @param {HTMLElement | null} el */
function markDrop(el) {
  if (dropEl === el) return;
  if (dropEl) dropEl.classList.remove('drop');
  dropEl = el;
  if (el) el.classList.add('drop');
}

export function endDrag() {
  view.drag = null;
  markDrop(null);
  for (const el of document.querySelectorAll('.dragging')) el.classList.remove('dragging');
}

/**
 * el takes what is dragged when accepts(drag) says so. onDrop gets it, and whether Shift was held.
 * @param {HTMLElement} el
 * @param {(drag: Drag) => boolean} accepts
 * @param {(drag: Drag, shift: boolean) => void} onDrop
 */
export function dropTarget(el, accepts, onDrop) {
  el.addEventListener('dragover', (e) => {
    const { drag } = view;
    if (!drag || !accepts(drag)) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = drag.kind === 'card' && !e.shiftKey ? 'copy' : 'move';
    markDrop(el);
  });
  el.addEventListener('dragleave', (e) => {
    if (dropEl === el && !el.contains(/** @type {Node | null} */ (e.relatedTarget))) markDrop(null);
  });
  el.addEventListener('drop', (e) => {
    const { drag } = view;
    if (!drag || !accepts(drag)) return;
    e.preventDefault();
    endDrag();
    onDrop(drag, e.shiftKey);
  });
}

/**
 * A card dropped on a group joins it and stays where it was; with Shift it moves.
 * Dropped on “No group” (groupId ''), it leaves the group whose lane it came from.
 * @param {CardDrag} what
 * @param {string} groupId
 * @param {boolean} move
 */
export async function dropCard(what, groupId, move) {
  const acc = state.accounts.find((a) => a.id === what.id);
  if (!acc) return;
  const title = titleOf(acc);
  const group = groupOf(groupId);
  const from = groupOf(what.from);
  /** @type {{ add: string[], remove: string[] }} */
  const body = { add: [], remove: [] };
  let done;
  if (!group) {
    if (!from) return;
    body.remove.push(from.id);
    done = `Took ${title} out of ${from.name}`;
  } else if (move && from) {
    body.add.push(group.id);
    body.remove.push(from.id);
    done = `Moved ${title} from ${from.name} to ${group.name}`;
  } else if (acc.groups.includes(group.id)) {
    toast(`${title} is already in ${group.name}`);
    return;
  } else {
    body.add.push(group.id);
    done = `Added ${title} to ${group.name}`;
    if (from) done += `. It is still in ${from.name}; hold Shift while dropping to move it.`;
  }
  try {
    await api('POST', `/api/accounts/${acc.id}/groups`, body);
    await refresh();
    toast(done);
  } catch (err) {
    toast(reason(err), true);
  }
}

/**
 * A dropped lane takes the place of the lane it was dropped on.
 * @param {LaneDrag} what
 * @param {string} targetId
 */
export async function dropLane(what, targetId) {
  const ids = state.groups.map((g) => g.id);
  const from = ids.indexOf(what.id);
  const to = ids.indexOf(targetId);
  if (from < 0 || to < 0 || from === to) return;
  ids.splice(from, 1);
  ids.splice(to, 0, what.id);
  try {
    await saveGroupOrder(ids);
    redraw();
  } catch (err) {
    toast(reason(err), true);
  }
}
