// @ts-check
// The sidebar: every page you can go to, with how many accounts each one has.

/** @import { Account, Kid } from './types.js' */
import { go } from './actions.js';
import { $, h } from './dom.js';
import { dropCard, dropTarget } from './drag.js';
import { openGroupDialog } from './group-dialog.js';
import { projectNames, svcKey, tagNames } from './logic.js';
import { openServiceDialog } from './service-dialog.js';
import { serviceIcon } from './service-icons.js';
import {
  colorOf, folded, hasProjects, identityDirs, identityLong, identityText, profileOf, saveSet,
  serviceEntries, serviceUrl, state, view,
} from './store.js';

/**
 * @param {string} kind
 * @param {string} key
 * @param {string} label
 * @param {number} count
 * @param {{ color?: string, icon?: Node, warn?: boolean, title?: string }} [opts]
 */
function navItem(kind, key, label, count, opts) {
  const o = opts || {};
  const current = !view.query && view.nav.kind === kind && view.nav.key === key;
  const item = h('button', {
    type: 'button', class: 'nav-item' + (o.warn ? ' warn' : ''),
    'aria-current': current ? 'page' : null, title: o.title || label,
    onclick: () => go(kind, key),
  },
    o.color && h('span', { class: 'dot', color: o.color }),
    o.icon,
    h('span', { class: 'name' }, label),
    h('span', { class: 'count' }, String(count)));
  // A card can be dropped on a group here too, which is the way into a group that has no lane yet.
  if (kind === 'group') {
    dropTarget(item, (d) => d.kind === 'card' && d.from !== key,
      (d, move) => { if (d.kind === 'card') dropCard(d, key, move); });
  }
  return item;
}

/**
 * A list in the sidebar that can be folded away.
 * @param {string} id
 * @param {string} title
 * @param {...(Kid | Kid[])} items
 */
function navSection(id, title, ...items) {
  const section = h('details', { class: 'nav-list', open: !folded.has(id) },
    h('summary', {}, h('h2', {}, title)),
    h('div', { class: 'nav-items' }, ...items));
  section.addEventListener('toggle', () => {
    if (section.open) folded.delete(id); else folded.add(id);
    saveSet('navFolded', folded);
  });
  return section;
}

export function renderNav() {
  /** @param {(acc: Account) => boolean} test */
  const count = (test) => state.accounts.filter(test).length;
  // With no project anywhere there is nothing to choose between, so the list is left out.
  const projects = hasProjects() ? projectNames(state.accounts) : [];
  const tags = tagNames(state.accounts);
  /** @param {string} text */
  const note = (text) => h('p', { class: 'nav-note' }, text);
  /**
   * @param {string} label
   * @param {() => void} onclick
   */
  const action = (label, onclick) => h('button', { type: 'button', class: 'nav-item action', onclick }, label);
  $('nav').replaceChildren(
    h('div', { class: 'nav-items' }, navItem('all', '', 'All accounts', state.accounts.length)),
    ...(projects.length > 0 ? [navSection('projects', 'Projects',
      projects.map((name) => navItem('project', name, name || 'No project', count((a) => a.project === name))))] : []),
    navSection('groups', 'Groups',
      state.groups.map((g) => navItem('group', g.id, g.name, count((a) => a.groups.includes(g.id)))),
      action('New group', () => openGroupDialog(null))),
    navSection('tags', 'Tags',
      tags.map((tag) => navItem('tag', tag, `#${tag}`, count((a) => a.tags.includes(tag)))),
      !tags.length && note('Type tags on an account and they are listed here.')),
    navSection('identities', 'Identities',
      identityDirs().map((dir) => {
        const p = profileOf(dir);
        return navItem('identity', dir, p ? identityText(dir) : `Missing “${dir}”`,
          count((a) => a.profile === dir), { color: colorOf(dir), warn: !p, title: p && identityLong(dir) });
      })),
    navSection('services', 'Services',
      serviceEntries().map((s) => navItem('service', s.key, s.name, count((a) => svcKey(a.service) === s.key),
        { icon: serviceIcon(s.name, serviceUrl(s.key)) })),
      action('New service', () => openServiceDialog(null))));
}
