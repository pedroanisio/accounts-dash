// @ts-check
// The whole page, drawn from the data: sidebar, heading, and the accounts of the page you are on.

/** @import { Account, Kid } from './types.js' */
import { renderCard, renderGrid, renderRow } from './cards.js';
import { $, h } from './dom.js';
import { openGroupDialog } from './group-dialog.js';
import { packAllLanes, renderLanes } from './lanes.js';
import { plural, projectNames, sortAccounts } from './logic.js';
import { renderHead } from './page-head.js';
import { listVisible } from './selection.js';
import { renderNav } from './sidebar.js';
import { collapsed, groupOf, matches, navIsValid, pageAccounts, saveNav, state, view } from './store.js';

const RECENT = 5;               // how many accounts “Recent” shows

/**
 * A group's own page would be a single lane, so it lists its accounts side by side.
 * @param {Account[]} items
 * @param {'h3' | 'h4'} headingTag
 */
function renderAccounts(items, headingTag) {
  return view.nav.kind === 'group' ? renderGrid(items) : renderLanes(items, headingTag);
}

/**
 * One project's accounts under its name, which folds them away.
 * @param {string} project
 * @param {Account[]} items
 */
function renderSection(project, items) {
  const section = h('details', { class: 'section', open: !collapsed.has(project) },
    h('summary', {},
      h('h3', {}, project || 'No project'),
      h('span', { class: 'count' }, plural(items.length, 'account', 'accounts'))),
    renderAccounts(items, 'h4'));
  section.addEventListener('toggle', () => {
    if (section.open) collapsed.delete(project); else collapsed.add(project);
    packAllLanes();
    listVisible();
  });
  return section;
}

/** The accounts opened last, most recent first. Left out while everything fits on one screen anyway. */
function renderRecent() {
  const recent = state.accounts.filter((a) => a.last_opened)
    .sort((a, b) => b.last_opened - a.last_opened).slice(0, RECENT);
  if (state.accounts.length <= RECENT || !recent.length) return null;
  return h('section', { class: 'recent', 'aria-label': 'Recent' },
    h('h3', {}, 'Recent'),
    h('div', { class: 'cards' }, recent.map((acc) => renderCard(acc, null))));
}

/**
 * What a page with nothing on it says.
 * @param {string} title
 * @param {string} text
 * @param {Kid} [action]
 */
function emptyBox(title, text, action) {
  return h('div', { class: 'empty' }, h('strong', {}, title), text, action && h('div', { class: 'empty-action' }, action));
}

/** Draw everything again from the data. */
export function render() {
  if (!navIsValid()) { view.nav = { kind: 'all', key: '' }; saveNav(); }
  const { nav, query } = view;

  const banner = $('banner');
  banner.hidden = Boolean(state.chrome);
  if (!state.chrome) banner.textContent = 'Chrome was not found on this machine, so accounts cannot be opened.';
  $('summary').textContent = state.chrome ? `Opens in ${state.chrome}` : '';

  renderNav();
  const items = query ? sortAccounts(state.accounts.filter(matches)) : pageAccounts();
  renderHead(items);

  const page = $('page');
  page.replaceChildren();
  if (!state.accounts.length) {
    page.append(emptyBox('No accounts registered yet',
      'Use “Suggest from history” to pick up the services each identity already uses, or add one by hand.'));
  } else if (!items.length && query) {
    page.append(emptyBox('No accounts match', 'Try fewer words.'));
  } else if (!items.length && nav.kind === 'group') {
    page.append(emptyBox('This group is empty', 'Choose which accounts belong to it.',
      h('button', { type: 'button', class: 'primary', onclick: () => openGroupDialog(groupOf(nav.key)) }, 'Choose accounts')));
  } else if (!items.length && nav.kind === 'service') {
    page.append(emptyBox('No accounts on this service yet', 'Use “Add account” to register the first one.'));
  } else if (!items.length) {
    page.append(emptyBox('No accounts for this identity', 'Use “Add account” to register the first one.'));
  } else if (query) {
    page.append(h('div', { class: 'results' }, items.map(renderRow)));
  } else {
    const recent = nav.kind === 'all' && renderRecent();
    if (recent) page.append(recent);
    const projects = projectNames(items);
    if (nav.kind === 'project' || (projects.length === 1 && projects[0] === '')) {
      // One project, or none at all: a heading over the accounts would say nothing.
      page.append(renderAccounts(items, 'h3'));
    } else {
      for (const project of projects) {
        page.append(renderSection(project, items.filter((a) => a.project === project)));
      }
    }
  }
  packAllLanes();
  listVisible();
}
