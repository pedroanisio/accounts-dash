// @ts-check
// What the page knows: the server's data, where the page is, and the small preferences
// kept in this browser. Reading it is done through the functions below. It draws nothing;
// a module that changed something calls redraw().

/** @import { Account, Group, Nav, Profile, Service, State, View } from './types.js' */
import { matchesQuery, svcKey } from './logic.js';

const IDENTITY_COLORS = ['#3b82f6', '#f59e0b', '#10b981', '#ec4899', '#8b5cf6', '#06b6d4', '#ef4444', '#84cc16'];

/** The server's data, replaced by each GET /api/state. @type {State} */
export const state = { profiles: [], accounts: [], groups: [], services: [], site_icons: [], chrome: null };

/** @type {View} */
export const view = { nav: readNav(), query: '', selected: 0, navigated: false, drag: null };

/** Project sections folded on the current page. Not saved. @type {Set<string>} */
export const collapsed = new Set();
/** Sidebar sections folded. */
export const folded = readSet('navFolded');
/** Lanes folded: group ids, and 'none' for “No group”. */
export const foldedLanes = readSet('lanesFolded');

// ── Preferences, kept in this browser ───────────────────────────────────

/** @returns {Nav} */
function readNav() {
  try {
    const saved = JSON.parse(localStorage.getItem('nav') ?? 'null');
    if (saved && typeof saved.kind === 'string') return { kind: saved.kind, key: String(saved.key ?? '') };
  } catch { /* preference only */ }
  return { kind: 'all', key: '' };
}
export function saveNav() {
  try { localStorage.setItem('nav', JSON.stringify(view.nav)); } catch { /* preference only */ }
}

/**
 * @param {string} key
 * @returns {Set<string>}
 */
function readSet(key) {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? 'null');
    if (Array.isArray(saved)) return new Set(saved.map(String));
  } catch { /* preference only */ }
  return new Set();
}
/**
 * @param {string} key
 * @param {Set<string>} set
 */
export function saveSet(key, set) {
  try { localStorage.setItem(key, JSON.stringify([...set])); } catch { /* preference only */ }
}

// ── Drawing again ───────────────────────────────────────────────────────

let renderer = () => {};

/**
 * The page's entry names the function that draws it. Modules below the page call redraw()
 * and so never import the page, which imports them.
 * @param {() => void} fn
 */
export function setRenderer(fn) {
  renderer = fn;
}
export function redraw() {
  renderer();
}

// ── Reading the data ────────────────────────────────────────────────────

/**
 * @param {string} dir
 * @returns {Profile | undefined}
 */
export function profileOf(dir) {
  return state.profiles.find((p) => p.dir === dir);
}
/**
 * @param {string | null} id
 * @returns {Group | undefined}
 */
export function groupOf(id) {
  return state.groups.find((g) => g.id === id);
}
/**
 * @param {string} key  a service name reduced by svcKey
 * @returns {Service | undefined}
 */
export function serviceOf(key) {
  return state.services.find((s) => svcKey(s.name) === key);
}
/**
 * The service's start address, else the address of an account on it, else ''.
 * @param {string} key
 */
export function serviceUrl(key) {
  const known = serviceOf(key);
  if (known) return known.url;
  return state.accounts.find((a) => svcKey(a.service) === key)?.url || '';
}
/** @param {string} dir */
export function colorOf(dir) {
  const i = state.profiles.findIndex((p) => p.dir === dir);
  return i < 0 ? '#9ca3af' : IDENTITY_COLORS[i % IDENTITY_COLORS.length];
}
/**
 * The name an identity goes by: the short name you gave it, else its email.
 * @param {string} dir
 */
export function identityText(dir) {
  const p = profileOf(dir);
  return p ? (p.nick || p.email || p.name) : `missing profile “${dir}”`;
}
/**
 * The same with the email next to a short name, for where you choose or check an identity.
 * @param {string} dir
 */
export function identityLong(dir) {
  const p = profileOf(dir);
  if (!p) return `missing profile “${dir}”`;
  const own = p.email || p.name;
  return p.nick && p.nick !== own ? `${p.nick} — ${own}` : own;
}
export function hasProjects() {
  return state.accounts.some((a) => a.project);
}

/**
 * Services that have accounts, plus the ones you added yourself even when unused.
 * @returns {{ key: string, name: string }[]}
 */
export function serviceEntries() {
  const names = new Map();
  for (const s of state.services) if (s.id) names.set(svcKey(s.name), s.name);
  for (const acc of state.accounts) {
    const key = svcKey(acc.service);
    if (!names.has(key)) names.set(key, serviceOf(key)?.name || acc.service);
  }
  return [...names].map(([key, name]) => ({ key, name })).sort((a, b) => a.name.localeCompare(b.name));
}
/** Every identity to list: the Chrome profiles, then profiles that only accounts still name. */
export function identityDirs() {
  const dirs = state.profiles.map((p) => p.dir);
  for (const acc of state.accounts) if (!dirs.includes(acc.profile)) dirs.push(acc.profile);
  return dirs;
}

/**
 * How many accounts there are for each value of key(account).
 * @param {(acc: Account) => string} key
 * @returns {Map<string, number>}
 */
export function countBy(key) {
  const counts = new Map();
  for (const acc of state.accounts) counts.set(key(acc), (counts.get(key(acc)) || 0) + 1);
  return counts;
}

/**
 * Whether the account answers the search.
 * @param {Account} acc
 */
export function matches(acc) {
  const p = profileOf(acc.profile);
  const groups = acc.groups.map((id) => groupOf(id)?.name);
  return matchesQuery(view.query, [acc.service, acc.label, acc.project, acc.env, acc.login, acc.notes,
    p?.nick, p?.email, p?.name, ...groups, ...acc.tags]);
}

// ── Where the page is ───────────────────────────────────────────────────

/** Whether the page the sidebar points at still exists. */
export function navIsValid() {
  const { nav } = view;
  if (nav.kind === 'all') return true;
  if (nav.kind === 'project') return hasProjects() && state.accounts.some((a) => a.project === nav.key);
  if (nav.kind === 'group') return Boolean(groupOf(nav.key));
  if (nav.kind === 'identity') return identityDirs().includes(nav.key);
  if (nav.kind === 'tag') return state.accounts.some((a) => a.tags.includes(nav.key));
  if (nav.kind === 'service') return serviceEntries().some((s) => s.key === nav.key);
  return false;
}

/** The accounts of the page the sidebar points at. */
export function pageAccounts() {
  const { nav } = view;
  if (nav.kind === 'project') return state.accounts.filter((a) => a.project === nav.key);
  if (nav.kind === 'group') return state.accounts.filter((a) => a.groups.includes(nav.key));
  if (nav.kind === 'identity') return state.accounts.filter((a) => a.profile === nav.key);
  if (nav.kind === 'tag') return state.accounts.filter((a) => a.tags.includes(nav.key));
  if (nav.kind === 'service') return state.accounts.filter((a) => svcKey(a.service) === nav.key);
  return state.accounts;
}
