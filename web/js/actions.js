// @ts-check
// Things the page does that are not tied to one dialog or one part of the screen:
// load the data, change page, open accounts.

/** @import { Account, Group } from './types.js' */
import { api } from './api.js';
import { $, reason, toast } from './dom.js';
import { isProd, plural, titleOf } from './logic.js';
import { collapsed, identityText, redraw, saveNav, state, view } from './store.js';

const MANY_TABS = 5;            // “Open all” asks before opening more tabs than this

/** Ask the server for everything again and draw it. */
export async function refresh() {
  if (view.drag) return;   // redrawing would take away what is being dragged
  try {
    Object.assign(state, await api('GET', '/api/state'));
    redraw();
  } catch (err) {
    toast(`Could not load the registry: ${reason(err)}`, true);
  }
}

/**
 * Go to a page from the sidebar.
 * @param {string} kind
 * @param {string} [key]
 */
export function go(kind, key) {
  const fromSidebar = $('nav').contains(document.activeElement);
  view.nav = { kind, key: key || '' };
  saveNav();
  collapsed.clear();
  $('search', HTMLInputElement).value = '';
  view.query = '';
  view.selected = 0;
  view.navigated = false;
  redraw();
  if (fromSidebar) {
    const current = $('nav').querySelector('[aria-current]');
    if (current instanceof HTMLElement) current.focus();
  }
}

/**
 * Go to a page after a save, with fresh data.
 * @param {string} kind
 * @param {string} key
 */
export function showPage(kind, key) {
  $('search', HTMLInputElement).value = '';
  view.query = '';
  view.nav = { kind, key };
  saveNav();
  return refresh();
}

/**
 * @param {string} id
 * @param {boolean} [newWindow]
 */
export async function openAccount(id, newWindow) {
  const acc = state.accounts.find((a) => a.id === id);
  if (!acc) return;
  try {
    /** @type {{ account: Account }} */
    const res = await api('POST', `/api/open/${id}`, { new_window: Boolean(newWindow) });
    Object.assign(acc, res.account);
    toast(`Opened ${titleOf(acc)} as ${identityText(acc.profile)}`);
    redraw();
  } catch (err) {
    toast(reason(err), true);
  }
}

/**
 * Open several accounts, one tab each.
 * @param {Account[]} list
 * @param {string} where  said in the messages: “in Daily”
 */
export async function openSet(list, where) {
  const what = `${plural(list.length, 'account', 'accounts')} ${where}`;
  // Neither production nor a pile of tabs is opened by a single stray click.
  const prod = list.filter((acc) => isProd(acc.env)).length;
  const notes = [];
  if (list.length > MANY_TABS) notes.push(`That is ${list.length} tabs.`);
  if (prod) notes.push(`${prod === list.length ? 'All of them are' : prod === 1 ? '1 of them is' : `${prod} of them are`} production.`);
  if (notes.length && !confirm(`Open all ${what}? ${notes.join(' ')}`)) return;
  let done = 0;
  try {
    for (const acc of list) {
      /** @type {{ account: Account }} */
      const res = await api('POST', `/api/open/${acc.id}`, { new_window: false });
      Object.assign(acc, res.account);
      done += 1;
    }
    toast(`Opened ${what}`);
  } catch (err) {
    toast(`Opened ${done} of ${list.length}. ${reason(err)}`, true);
  }
  redraw();
}

/** @param {string} dir */
export async function openProfile(dir) {
  try {
    await api('POST', '/api/open-profile', { profile: dir });
    toast(`Opened the ${identityText(dir)} profile`);
  } catch (err) {
    toast(reason(err), true);
  }
}

/**
 * Save the order of the groups, which is the order of their lanes.
 * @param {string[]} ids
 */
export async function saveGroupOrder(ids) {
  /** @type {{ groups: Group[] }} */
  const res = await api('POST', '/api/groups/order', { ids });
  state.groups = res.groups;
}
