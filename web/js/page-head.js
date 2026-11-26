// @ts-check
// The heading over a page: what it shows, how much of it, and what can be done with it.

/** @import { Account } from './types.js' */
import { openProfile, openSet } from './actions.js';
import { identChip } from './cards.js';
import { $, h } from './dom.js';
import { openGroupDialog } from './group-dialog.js';
import { openIdentityDialog } from './identity-dialog.js';
import { plural } from './logic.js';
import { openServiceDialog } from './service-dialog.js';
import { serviceIcon } from './service-icons.js';
import { groupOf, identityText, profileOf, serviceOf, serviceUrl, state, view } from './store.js';
import { openTagDialog } from './tag-dialog.js';

/** @param {Account[]} items  the accounts the page shows */
export function renderHead(items) {
  const { nav, query } = view;
  const dirs = [...new Set(items.map((a) => a.profile))];
  const nProjects = new Set(items.map((a) => a.project).filter(Boolean)).size;
  const accounts = plural(items.length, 'account', 'accounts');
  let kicker = '';
  let title = 'All accounts';
  /** @type {(string | HTMLElement)[]} */
  let sub = [`${accounts} across ${plural(state.profiles.length, 'identity', 'identities')}`];
  /** @type {HTMLElement | null} */
  let icon = null;
  /** @type {HTMLElement[]} */
  const actions = [];

  if (query) {
    kicker = 'Search';
    title = `“${query}”`;
    sub = [plural(items.length, 'match', 'matches')];
  } else if (nav.kind === 'project') {
    kicker = 'Project';
    title = nav.key || 'No project';
    sub = [accounts, ...dirs.map(identChip)];
  } else if (nav.kind === 'group') {
    const group = groupOf(nav.key);
    // The page is checked before it is drawn (navIsValid), so the group is there.
    if (!group) throw new Error(`There is no group “${nav.key}”.`);
    kicker = 'Group';
    title = group.name;
    sub = [nProjects ? `${accounts} from ${plural(nProjects, 'project', 'projects')}` : accounts,
      ...dirs.map(identChip)];
    if (items.length > 1) {
      actions.push(h('button', { type: 'button', onclick: () => openSet(items, `in ${group.name}`) }, 'Open all'));
    }
    actions.push(h('button', { type: 'button', onclick: () => openGroupDialog(group) }, 'Edit group'));
  } else if (nav.kind === 'identity') {
    const p = profileOf(nav.key);
    kicker = 'Identity';
    title = p ? identityText(nav.key) : `Missing profile “${nav.key}”`;
    sub = [accounts];
    if (p && p.nick && p.nick !== (p.email || p.name)) sub.push(p.email || p.name);
    if (p && p.email && p.name !== p.email) sub.push(p.name);
    if (p && p.email && !p.domain) sub.push('personal');
    if (p && p.helper === true) sub.push('reuses open tabs');
    if (p && p.helper === false) sub.push('opens a new tab each time (tab helper not installed)');
    if (!p) sub.push('This Chrome profile no longer exists. Edit its accounts to pick another identity.');
    if (p) {
      actions.push(h('button', { type: 'button', onclick: () => openIdentityDialog(nav.key) },
        p.nick ? 'Rename' : 'Give it a short name'));
      actions.push(h('button', { type: 'button', onclick: () => openProfile(nav.key) }, 'Open profile'));
    }
  } else if (nav.kind === 'tag') {
    kicker = 'Tag';
    title = `#${nav.key}`;
    sub = [accounts, ...dirs.map(identChip)];
    actions.push(h('button', { type: 'button', onclick: () => openTagDialog(nav.key) }, 'Rename tag'));
  } else if (nav.kind === 'service') {
    const known = serviceOf(nav.key);
    kicker = 'Service';
    title = known ? known.name : items[0]?.service || nav.key;
    icon = serviceIcon(title, serviceUrl(nav.key), 'xl');
    sub = [accounts];
    if (known) {
      sub.push(known.url, known.id ? 'Added by you' : 'Built in');
      if (known.id) actions.push(h('button', { type: 'button', onclick: () => openServiceDialog(known) }, 'Edit service'));
    } else {
      // Typed on an account but not in the list, so no URL is filled in for it yet.
      sub.push('Not in your service list');
      actions.push(h('button', {
        type: 'button', onclick: () => openServiceDialog(null, { name: title, url: items[0]?.url }),
      }, 'Add to services'));
    }
  }

  $('page-head').replaceChildren(
    ...(icon ? [icon] : []),
    h('div', { class: 'text' },
      kicker && h('div', { class: 'kicker' }, kicker),
      h('h2', {}, title),
      h('div', { class: 'sub' }, sub.map((s) => (typeof s === 'string' ? h('span', {}, s) : s)))),
    ...actions);
}
