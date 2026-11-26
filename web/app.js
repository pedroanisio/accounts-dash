'use strict';

const IDENTITY_COLORS = ['#3b82f6', '#f59e0b', '#10b981', '#ec4899', '#8b5cf6', '#06b6d4', '#ef4444', '#84cc16'];
const ENV_ORDER = ['production', 'staging', 'lab'];
const RECENT = 5;               // accounts in the “Recent” strip: one row on a wide window
const LANE_MIN = 220;           // narrowest a lane gets before the lanes take fewer columns
const LANE_GAP = 12;            // space between lanes, the same as in style.css
const LANE_CARD = 200;          // narrowest card inside a lane, the same as in style.css
const MANY_TABS = 5;            // “Open all” asks before opening more tabs than this

const state = { profiles: [], accounts: [], groups: [], services: [], site_icons: [], chrome: null };
let nav = readNav();            // which page the sidebar points at: { kind, key }
let query = '';
let visibleIds = [];
let visibleEls = [];
let selected = 0;
let navigated = false;
let editingId = null;
let editingGroupId = null;
let editingServiceId = null;
let editingTag = '';
let presetUrl = '';
let toastTimer = null;
const collapsed = new Set();    // project sections folded on the current page
const folded = readSet('navFolded');        // sidebar sections folded
const foldedLanes = readSet('lanesFolded'); // lanes folded: group ids, and 'none' for “No group”
let drag = null;                // what is being dragged: { kind: 'card', id, from } or { kind: 'lane', id }
let dropEl = null;              // where it would land, marked on screen

const $ = (id) => document.getElementById(id);

function readNav() {
  try {
    const saved = JSON.parse(localStorage.getItem('nav'));
    if (saved && typeof saved.kind === 'string') return { kind: saved.kind, key: String(saved.key ?? '') };
  } catch { /* preference only */ }
  return { kind: 'all', key: '' };
}
function saveNav() {
  try { localStorage.setItem('nav', JSON.stringify(nav)); } catch { /* preference only */ }
}

function readSet(key) {
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (Array.isArray(saved)) return new Set(saved.map(String));
  } catch { /* preference only */ }
  return new Set();
}
function saveSet(key, set) {
  try { localStorage.setItem(key, JSON.stringify([...set])); } catch { /* preference only */ }
}

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'color') el.style.setProperty('--c', v);
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid);
  }
  return el;
}

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-Accounts-Dash': '1' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

function toast(message, isError) {
  const el = $('toast');
  el.textContent = message;
  el.className = 'toast' + (isError ? ' error' : '');
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, Math.max(isError ? 6000 : 2600, message.length * 55));
}

function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}
function profileOf(dir) {
  return state.profiles.find((p) => p.dir === dir);
}
function groupOf(id) {
  return state.groups.find((g) => g.id === id);
}
function svcKey(name) {
  return name.trim().toLowerCase();
}
function serviceOf(key) {
  return state.services.find((s) => svcKey(s.name) === key);
}
function serviceUrl(key) {
  const known = serviceOf(key);
  if (known) return known.url;
  return (state.accounts.find((a) => svcKey(a.service) === key) || {}).url || '';
}
function colorOf(dir) {
  const i = state.profiles.findIndex((p) => p.dir === dir);
  return i < 0 ? '#9ca3af' : IDENTITY_COLORS[i % IDENTITY_COLORS.length];
}
// The name an identity goes by: the short name you gave it, else its email.
function identityText(dir) {
  const p = profileOf(dir);
  return p ? (p.nick || p.email || p.name) : `missing profile “${dir}”`;
}
// The same with the email next to a short name, for where you choose or check an identity.
function identityLong(dir) {
  const p = profileOf(dir);
  if (!p) return `missing profile “${dir}”`;
  const own = p.email || p.name;
  return p.nick && p.nick !== own ? `${p.nick} — ${own}` : own;
}
function hasProjects() {
  return state.accounts.some((a) => a.project);
}
function titleOf(acc) {
  return acc.service + (acc.label ? ` · ${acc.label}` : '');
}
function isProd(env) {
  return /^prod/.test(env || '');
}

// ── Service icons ───────────────────────────────────────────────────────

const ICONS = window.SERVICE_ICONS || { icons: {}, names: {} };
const SVG_NS = 'http://www.w3.org/2000/svg';

function iconKey(text) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, '');
}
function hostOf(url) {
  try { return new URL(url).hostname.toLowerCase(); } catch { return ''; }
}

// A brand colour that would vanish into the page is drawn in the text colour ("ink"),
// and a dark or light one is adjusted by the theme ("deep", "pale").
function iconTone(hex) {
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  if (lum < 0.03 || lum > 0.92) return 'ink';
  return lum < 0.14 ? 'deep' : lum > 0.55 ? 'pale' : '';
}

// Where the icon for a service comes from: a bundled brand icon for a known name,
// else the site icon Chrome saved for the service's address, else nothing.
function findIcon(name, url) {
  const exact = ICONS.names[iconKey(name)];
  if (exact) return { slug: exact };
  const known = serviceOf(svcKey(name));
  for (const host of [known && hostOf(known.url), hostOf(url)]) {
    if (host && state.site_icons.includes(host)) return { host };
  }
  // “GitHub Enterprise” still gets the GitHub icon.
  const words = name.toLowerCase().split(/[\s\-–—:/()]+/).filter(Boolean);
  for (let n = words.length - 1; n > 0; n -= 1) {
    const lead = iconKey(words.slice(0, n).join(''));
    if (lead.length > 2 && ICONS.names[lead]) return { slug: ICONS.names[lead] };
  }
  return null;
}

const BLANK_ICON = 'M4 4h6.5v6.5H4zM13.5 4H20v6.5h-6.5zM4 13.5h6.5V20H4zM13.5 13.5H20V20h-6.5z';

function svgIcon(d) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  const path = document.createElementNS(SVG_NS, 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  path.setAttribute('d', d);
  svg.append(path);
  return svg;
}

// Some sites save an icon drawn in one flat white or black, made for the other theme's
// tab strip. It is marked so the style sheet can flip it where it would not show.
const flatArt = new Map();   // host -> 'light-art', 'dark-art' or ''
function markFlatArt(img, box, host) {
  if (!flatArt.has(host)) {
    let kind = '';
    try {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 16;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      ctx.drawImage(img, 0, 0, 16, 16);
      const px = ctx.getImageData(0, 0, 16, 16).data;
      let solid = 0;
      let light = 0;
      let dark = 0;
      for (let i = 0; i < px.length; i += 4) {
        if (px[i + 3] < 128) continue;
        solid += 1;
        const lum = (0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]) / 255;
        if (lum > 0.8) light += 1; else if (lum < 0.2) dark += 1;
      }
      // A filled square shows on any background, so only cut-out shapes are marked.
      if (solid && solid <= 256 * 0.85) {
        kind = light >= solid * 0.95 ? 'light-art' : dark >= solid * 0.95 ? 'dark-art' : '';
      }
    } catch { /* the picture is shown as it is */ }
    flatArt.set(host, kind);
  }
  if (flatArt.get(host)) box.classList.add(flatArt.get(host));
}

// size: '' (inline, 18px), 'lg' (list rows) or 'xl' (page head)
function serviceIcon(name, url, size) {
  const label = (name || '').trim();
  const box = h('span', { class: 'sico' + (size ? ` ${size}` : ''), 'aria-hidden': 'true' });
  const letter = () => {
    box.replaceChildren();
    box.classList.add('letter');
    // Drawn by the style sheet, so the letter never ends up in copied or read-out text.
    box.dataset.letter = ((label.match(/[\p{L}\p{N}]/u) || [''])[0]).toUpperCase();
  };
  const hit = label ? findIcon(label, url || '') : null;
  if (!label) {
    box.append(svgIcon(BLANK_ICON));   // nothing chosen yet
    box.classList.add('blank');
  } else if (hit && hit.slug) {
    const [hex, d] = ICONS.icons[hit.slug];
    box.append(svgIcon(d));
    box.style.setProperty('--ic', `#${hex}`);
    const tone = iconTone(hex);
    if (tone) box.classList.add(tone);
  } else if (hit) {
    box.append(h('img', {
      src: `/api/icon/${hit.host}`, alt: '', onerror: letter,
      onload: (e) => markFlatArt(e.target, box, hit.host),
    }));
  } else {
    letter();
  }
  return box;
}

function ago(unix) {
  if (!unix) return 'never opened';
  const s = Math.max(0, Date.now() / 1000 - unix);
  if (s < 60) return 'opened just now';
  if (s < 3600) return `opened ${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `opened ${Math.floor(s / 3600)} h ago`;
  const d = Math.floor(s / 86400);
  return d === 1 ? 'opened yesterday' : `opened ${d} days ago`;
}
function daysAgo(unix) {
  if (!unix) return 'unknown';
  const d = Math.floor((Date.now() / 1000 - unix) / 86400);
  return d <= 0 ? 'today' : d === 1 ? 'yesterday' : `${d} days ago`;
}

function matches(acc) {
  const p = profileOf(acc.profile) || {};
  const groups = acc.groups.map((id) => (groupOf(id) || {}).name);
  const hay = [acc.service, acc.label, acc.project, acc.env, acc.login, acc.notes, p.nick, p.email, p.name, ...groups, ...acc.tags]
    .join(' ').toLowerCase();
  return query.toLowerCase().split(/\s+/).filter(Boolean).every((t) => hay.includes(t));
}

function sortAccounts(list) {
  return list.slice().sort((a, b) =>
    a.service.localeCompare(b.service) || a.label.localeCompare(b.label));
}
function projectNames(list) {
  return [...new Set(list.map((a) => a.project))]
    .sort((a, b) => (a === '') - (b === '') || a.localeCompare(b));
}
function tagNames(list) {
  return [...new Set(list.flatMap((a) => a.tags))].sort((a, b) => a.localeCompare(b));
}
function parseTags(text) {
  return [...new Set(text.split(',').map((t) => t.trim().toLowerCase().replace(/\s+/g, ' ')).filter(Boolean))];
}
// Services that have accounts, plus the ones you added yourself even when unused.
function serviceEntries() {
  const names = new Map();
  for (const s of state.services) if (s.id) names.set(svcKey(s.name), s.name);
  for (const acc of state.accounts) {
    const key = svcKey(acc.service);
    if (!names.has(key)) names.set(key, (serviceOf(key) || {}).name || acc.service);
  }
  return [...names].map(([key, name]) => ({ key, name })).sort((a, b) => a.name.localeCompare(b.name));
}
function identityDirs() {
  const dirs = state.profiles.map((p) => p.dir);
  for (const acc of state.accounts) if (!dirs.includes(acc.profile)) dirs.push(acc.profile);
  return dirs;
}

// ── Navigation ──────────────────────────────────────────────────────────

function navIsValid() {
  if (nav.kind === 'all') return true;
  if (nav.kind === 'project') return hasProjects() && state.accounts.some((a) => a.project === nav.key);
  if (nav.kind === 'group') return Boolean(groupOf(nav.key));
  if (nav.kind === 'identity') return identityDirs().includes(nav.key);
  if (nav.kind === 'tag') return state.accounts.some((a) => a.tags.includes(nav.key));
  if (nav.kind === 'service') return serviceEntries().some((s) => s.key === nav.key);
  return false;
}

function pageAccounts() {
  if (nav.kind === 'project') return state.accounts.filter((a) => a.project === nav.key);
  if (nav.kind === 'group') return state.accounts.filter((a) => a.groups.includes(nav.key));
  if (nav.kind === 'identity') return state.accounts.filter((a) => a.profile === nav.key);
  if (nav.kind === 'tag') return state.accounts.filter((a) => a.tags.includes(nav.key));
  if (nav.kind === 'service') return state.accounts.filter((a) => svcKey(a.service) === nav.key);
  return state.accounts;
}

function go(kind, key) {
  const fromSidebar = $('nav').contains(document.activeElement);
  nav = { kind, key: key || '' };
  saveNav();
  collapsed.clear();
  $('search').value = '';
  query = '';
  selected = 0;
  navigated = false;
  render();
  if (fromSidebar) {
    const current = $('nav').querySelector('[aria-current]');
    if (current) current.focus();
  }
}

function navItem(kind, key, label, count, opts) {
  const o = opts || {};
  const current = !query && nav.kind === kind && nav.key === key;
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
  if (kind === 'group') dropTarget(item, (d) => d.kind === 'card' && d.from !== key, (d, move) => dropCard(d, key, move));
  return item;
}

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

function renderNav() {
  const count = (test) => state.accounts.filter(test).length;
  // With no project anywhere there is nothing to choose between, so the list is left out.
  const projects = hasProjects() ? projectNames(state.accounts) : [];
  const tags = tagNames(state.accounts);
  const note = (text) => h('p', { class: 'nav-note' }, text);
  const action = (label, onclick) => h('button', { type: 'button', class: 'nav-item action', onclick }, label);
  $('nav').replaceChildren(...[
    h('div', { class: 'nav-items' }, navItem('all', '', 'All accounts', state.accounts.length)),
    projects.length > 0 && navSection('projects', 'Projects',
      projects.map((name) => navItem('project', name, name || 'No project', count((a) => a.project === name)))),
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
      action('New service', () => openServiceDialog(null))),
  ].filter(Boolean));
}

// ── Page ────────────────────────────────────────────────────────────────

function identChip(dir) {
  return h('span', { class: 'ident' + (profileOf(dir) ? '' : ' warn') },
    h('span', { class: 'dot', color: colorOf(dir) }), identityText(dir));
}

function renderHead(items) {
  const dirs = [...new Set(items.map((a) => a.profile))];
  const nProjects = new Set(items.map((a) => a.project).filter(Boolean)).size;
  const accounts = plural(items.length, 'account', 'accounts');
  let kicker = '';
  let title = 'All accounts';
  let sub = [`${accounts} across ${plural(state.profiles.length, 'identity', 'identities')}`];
  let icon = null;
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
    title = known ? known.name : (items[0] || {}).service || nav.key;
    icon = serviceIcon(title, serviceUrl(nav.key), 'xl');
    sub = [accounts];
    if (known) {
      sub.push(known.url, known.id ? 'Added by you' : 'Built in');
      if (known.id) actions.push(h('button', { type: 'button', onclick: () => openServiceDialog(known) }, 'Edit service'));
    } else {
      // Typed on an account but not in the list, so no URL is filled in for it yet.
      sub.push('Not in your service list');
      actions.push(h('button', {
        type: 'button', onclick: () => openServiceDialog(null, { name: title, url: (items[0] || {}).url }),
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

// from: the lane the card is in (a group id, or '' for “No group”), null outside the lanes.
function renderCard(acc, from) {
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
        nav.kind !== 'identity' && [' ', h('span', { class: 'card-who' + (profileOf(acc.profile) ? '' : ' warn') },
          identityText(acc.profile))]),
      h('span', { class: 'card-meta' },
        h('span', { class: 'when' }, ago(acc.last_opened)),
        acc.tags.map((tag) => h('span', { class: 'tag' }, `#${tag}`)))),
    h('button', {
      type: 'button', class: 'card-edit', 'aria-label': `Edit ${titleOf(acc)}`,
      onclick: () => openAccountDialog(acc),
    }, 'Edit'));
  card.addEventListener('dragstart', (e) => startDrag(e, card, { kind: 'card', id: acc.id, from: from ?? null }, titleOf(acc)));
  card.addEventListener('dragend', endDrag);
  return card;
}

function renderGrid(items) {
  return h('div', { class: 'cards' }, sortAccounts(items).map((acc) => renderCard(acc, null)));
}

// lane: { group, name, where, list }; group is missing for the “No group” lane.
function renderLane(lane, headingTag) {
  const key = lane.group ? lane.group.id : 'none';
  const body = h('div', { class: lane.group ? 'lane-cards' : 'cards', hidden: foldedLanes.has(key) },
    lane.list.map((acc) => renderCard(acc, lane.group ? lane.group.id : '')));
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
  const el = h('div', { class: 'lane' + (lane.group ? '' : ' none') }, head, body);
  if (lane.group) {
    const id = lane.group.id;
    head.addEventListener('dragstart', (e) => startDrag(e, el, { kind: 'lane', id }, lane.name));
    head.addEventListener('dragend', endDrag);
    dropTarget(el, (d) => (d.kind === 'lane' ? d.id !== id : d.from !== id),
      (d, move) => (d.kind === 'lane' ? dropLane(d, id) : dropCard(d, id, move)));
  } else {
    // Dropped here, a card leaves the group whose lane it came from.
    dropTarget(el, (d) => d.kind === 'card' && Boolean(d.from), (d) => dropCard(d, '', false));
  }
  return el;
}

// Split a row of weights into `count` runs, in order, so that the heaviest run is as light
// as it can be. Returns how many weights each run takes.
function partition(weights, count) {
  const total = [0];
  for (const w of weights) total.push(total.at(-1) + w);
  const best = [];      // best[j][i]: the heaviest run when the first i weights make j runs
  const cut = [];       // cut[j][i]: where the last of those runs starts
  for (let j = 1; j <= count; j++) {
    best[j] = [];
    cut[j] = [];
    for (let i = j; i <= weights.length; i++) {
      best[j][i] = j === 1 ? total[i] : Infinity;
      cut[j][i] = 0;
      for (let from = j - 1; j > 1 && from < i; from++) {
        const heaviest = Math.max(best[j - 1][from], total[i] - total[from]);
        if (heaviest < best[j][i]) { best[j][i] = heaviest; cut[j][i] = from; }
      }
    }
  }
  const sizes = [];
  for (let j = count, i = weights.length; j >= 1; j--) {
    sizes.unshift(i - cut[j][i]);
    i = cut[j][i];
  }
  return sizes;
}

// Lanes are packed into as many columns as fit, every column in use and as even as the order
// allows. They read down a column, then across. CSS columns cannot do this: they fill from the
// left and leave the last ones empty.
function packLanes(box) {
  if (!box) return;
  const lanes = [...box.querySelectorAll('.lane')];
  const width = box.clientWidth || $('page').clientWidth;      // a folded section has no width
  const count = Math.max(1, Math.min(lanes.length, Math.floor((width + LANE_GAP) / (LANE_MIN + LANE_GAP))));
  // A lane's height in card rows, plus its heading. A wide lane sets its cards side by side.
  const inside = (width - LANE_GAP * (count - 1)) / count - 18;
  const perRow = Math.max(1, Math.floor((inside + 6) / (LANE_CARD + 6)));
  const sizes = partition(lanes.map((lane) => {
    const body = lane.querySelector('.lane-cards');
    return 0.6 + (body.hidden ? 0 : Math.ceil(body.children.length / perRow));
  }), count);
  if ([...box.children].map((col) => col.children.length).join() === sizes.join()) return;
  const active = document.activeElement;
  box.replaceChildren(...sizes.map((size) => h('div', { class: 'lane-col' }, lanes.splice(0, size))));
  if (box.contains(active)) active.focus({ preventScroll: true });   // moving an element drops its focus
}

function packAllLanes() {
  for (const box of document.querySelectorAll('.lanes')) packLanes(box);
}

// One lane per group, in the order you gave them, packed into columns. Under them, across
// the page, the accounts that are in no group. An account in several groups is in each lane.
function renderLanes(items, headingTag) {
  const sorted = sortAccounts(items);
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

// A group's own page would be a single lane, so it lists its accounts side by side.
function renderAccounts(items, headingTag) {
  return nav.kind === 'group' ? renderGrid(items) : renderLanes(items, headingTag);
}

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

// The accounts opened last, most recent first. Left out while everything fits on one screen anyway.
function renderRecent() {
  const recent = state.accounts.filter((a) => a.last_opened)
    .sort((a, b) => b.last_opened - a.last_opened).slice(0, RECENT);
  if (state.accounts.length <= RECENT || !recent.length) return null;
  return h('section', { class: 'recent', 'aria-label': 'Recent' },
    h('h3', {}, 'Recent'),
    h('div', { class: 'cards' }, recent.map((acc) => renderCard(acc, null))));
}

function renderRow(acc) {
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

function emptyBox(title, text, action) {
  return h('div', { class: 'empty' }, h('strong', {}, title), text, action && h('div', { class: 'empty-action' }, action));
}

function render() {
  if (!navIsValid()) { nav = { kind: 'all', key: '' }; saveNav(); }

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

// Accounts the arrow keys step through: what is on screen, in reading order.
function listVisible() {
  visibleEls = [...$('page').querySelectorAll('[data-id]')]
    .filter((el) => !el.closest('details:not([open]), [hidden]'));
  visibleIds = visibleEls.map((el) => el.dataset.id);
  selected = Math.min(selected, Math.max(0, visibleIds.length - 1));
  markSelected(false);
}

function markSelected(scroll) {
  const showSelection = query || navigated;
  for (const el of $('page').querySelectorAll('[data-id]')) {
    const on = showSelection && el === visibleEls[selected];   // an account can be on screen twice
    el.classList.toggle('selected', Boolean(on));
    if (on && scroll) el.scrollIntoView({ block: 'nearest' });
  }
}

async function refresh() {
  if (drag) return;   // redrawing would take away what is being dragged
  try {
    Object.assign(state, await api('GET', '/api/state'));
    render();
  } catch (err) {
    toast(`Could not load the registry: ${err.message}`, true);
  }
}

async function openAccount(id, newWindow) {
  const acc = state.accounts.find((a) => a.id === id);
  if (!acc) return;
  try {
    const res = await api('POST', `/api/open/${id}`, { new_window: Boolean(newWindow) });
    Object.assign(acc, res.account);
    toast(`Opened ${titleOf(acc)} as ${identityText(acc.profile)}`);
    render();
  } catch (err) {
    toast(err.message, true);
  }
}

async function openSet(list, where) {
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
      const res = await api('POST', `/api/open/${acc.id}`, { new_window: false });
      Object.assign(acc, res.account);
      done += 1;
    }
    toast(`Opened ${what}`);
  } catch (err) {
    toast(`Opened ${done} of ${list.length}. ${err.message}`, true);
  }
  render();
}

async function openProfile(dir) {
  try {
    await api('POST', '/api/open-profile', { profile: dir });
    toast(`Opened the ${identityText(dir)} profile`);
  } catch (err) {
    toast(err.message, true);
  }
}

// ── Dragging cards and lanes ────────────────────────────────────────────

function startDrag(e, el, what, text) {
  e.stopPropagation();
  drag = what;
  e.dataTransfer.effectAllowed = what.kind === 'card' ? 'copyMove' : 'move';
  e.dataTransfer.setData('text/plain', text);
  el.classList.add('dragging');
}
function markDrop(el) {
  if (dropEl === el) return;
  if (dropEl) dropEl.classList.remove('drop');
  dropEl = el;
  if (el) el.classList.add('drop');
}
function endDrag() {
  drag = null;
  markDrop(null);
  for (const el of document.querySelectorAll('.dragging')) el.classList.remove('dragging');
}

// el takes what is dragged when accepts(drag) says so. onDrop gets it, and whether Shift was held.
function dropTarget(el, accepts, onDrop) {
  el.addEventListener('dragover', (e) => {
    if (!drag || !accepts(drag)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = drag.kind === 'card' && !e.shiftKey ? 'copy' : 'move';
    markDrop(el);
  });
  el.addEventListener('dragleave', (e) => {
    if (dropEl === el && !el.contains(e.relatedTarget)) markDrop(null);
  });
  el.addEventListener('drop', (e) => {
    if (!drag || !accepts(drag)) return;
    e.preventDefault();
    const what = drag;
    endDrag();
    onDrop(what, e.shiftKey);
  });
}

// A card dropped on a group joins it and stays where it was; with Shift it moves.
// Dropped on “No group” (groupId ''), it leaves the group whose lane it came from.
async function dropCard(what, groupId, move) {
  const acc = state.accounts.find((a) => a.id === what.id);
  if (!acc) return;
  const title = titleOf(acc);
  const group = groupOf(groupId);
  const from = groupOf(what.from);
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
    toast(err.message, true);
  }
}

async function saveGroupOrder(ids) {
  const res = await api('POST', '/api/groups/order', { ids });
  state.groups = res.groups;
}

// A dropped lane takes the place of the lane it was dropped on.
async function dropLane(what, targetId) {
  const ids = state.groups.map((g) => g.id);
  const from = ids.indexOf(what.id);
  const to = ids.indexOf(targetId);
  if (from < 0 || to < 0 || from === to) return;
  ids.splice(from, 1);
  ids.splice(to, 0, what.id);
  try {
    await saveGroupOrder(ids);
    render();
  } catch (err) {
    toast(err.message, true);
  }
}

// ── Add / edit account ──────────────────────────────────────────────────

function openAccountDialog(acc) {
  const form = $('form-account');
  const here = query ? { kind: 'all', key: '' } : nav;   // a new account starts on the page you are on
  editingId = acc ? acc.id : null;
  presetUrl = '';
  $('dlg-account-title').textContent = acc ? 'Edit account' : 'Add account';
  $('btn-delete').hidden = !acc;
  $('account-error').hidden = true;

  const select = form.elements.profile;
  select.replaceChildren(...state.profiles.map((p) =>
    h('option', { value: p.dir },
      p.nick ? identityLong(p.dir) : p.email && p.name !== p.email ? `${p.email} — ${p.name}` : p.email || p.name)));
  if (acc && !profileOf(acc.profile)) {
    select.prepend(h('option', { value: '', disabled: true }, `Missing profile “${acc.profile}”`));
  }

  for (const field of ['service', 'label', 'project', 'env', 'url', 'login', 'notes']) {
    form.elements[field].value = acc ? acc[field] || '' : '';
  }
  if (!acc && here.kind === 'project') form.elements.project.value = here.key;
  if (!acc && here.kind === 'service') {
    const known = serviceOf(here.key);
    form.elements.service.value = known ? known.name : (pageAccounts()[0] || {}).service || '';
    if (known) { form.elements.url.value = known.url; presetUrl = known.url; }
  }
  form.elements.tags.value = acc ? acc.tags.join(', ') : here.kind === 'tag' ? here.key : '';
  const usedTags = tagNames(state.accounts);
  $('tag-picks').hidden = !usedTags.length;
  $('tag-picks').replaceChildren(...usedTags.map((tag) => h('button', {
    type: 'button', class: 'pick', 'data-tag': tag, onclick: () => toggleTag(tag),
  }, `#${tag}`)));
  syncTagPicks();
  if (acc) select.value = profileOf(acc.profile) ? acc.profile : '';
  else select.value = here.kind === 'identity' && profileOf(here.key) ? here.key : (state.profiles[0] || {}).dir || '';

  $('account-groups').hidden = !state.groups.length;
  $('account-groups-list').replaceChildren(...state.groups.map((g) => h('label', {},
    h('input', {
      type: 'checkbox', value: g.id,
      checked: acc ? acc.groups.includes(g.id) : here.kind === 'group' && here.key === g.id,
    }),
    g.name)));

  showFieldIcon('account-service-icon', form.elements.service.value, form.elements.url.value);
  $('dlg-account').showModal();
  form.elements.service.focus();
  // A new account starts with the list of services to choose from.
  if (!form.elements.service.value) serviceCombo.open(true);
}

// The buttons under the Tags field add or remove a tag that is already in use.
function toggleTag(tag) {
  const input = $('form-account').elements.tags;
  const now = parseTags(input.value);
  input.value = (now.includes(tag) ? now.filter((t) => t !== tag) : [...now, tag]).join(', ');
  syncTagPicks();
}
function syncTagPicks() {
  const chosen = parseTags($('form-account').elements.tags.value);
  for (const b of $('tag-picks').children) b.setAttribute('aria-pressed', String(chosen.includes(b.dataset.tag)));
}

function fillPresetUrl() {
  const form = $('form-account');
  const name = form.elements.service.value.trim().toLowerCase();
  const preset = state.services.find((s) => s.name.toLowerCase() === name);
  const url = form.elements.url;
  if (preset && (!url.value || url.value === presetUrl)) {
    url.value = preset.url;
    presetUrl = preset.url;
  }
  showFieldIcon('account-service-icon', form.elements.service.value, url.value);
}

// The icon inside a service name field, so you see what the name will look like.
function showFieldIcon(id, name, url) {
  $(id).replaceChildren(serviceIcon(name, url));
}

// ── Pickers: a text field with its own list of suggestions ──────────────

// How well a name answers what was typed; -1 is no match.
function matchRank(text, q) {
  const t = text.toLowerCase();
  if (t === q) return 0;
  if (t.startsWith(q)) return 1;
  if (t.split(/[^\p{L}\p{N}]+/u).some((word) => word.startsWith(q))) return 2;
  return q.length > 1 && t.includes(q) ? 3 : -1;
}

// getItems(q) returns { items: [{ value, rank, kids, group }], note }. With q empty it
// lists everything. onPick runs after a choice has been put in the field.
function makeCombo(input, getItems, onPick) {
  const box = input.closest('.combo');
  const list = box.querySelector('.combo-list');
  let options = [];
  let active = -1;

  const isOpen = () => !list.hidden;
  function close() {
    list.hidden = true;
    active = -1;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  }
  function setActive(i, scroll) {
    active = i;
    options.forEach((o, n) => o.el.setAttribute('aria-selected', String(n === i)));
    if (i < 0) return input.removeAttribute('aria-activedescendant');
    input.setAttribute('aria-activedescendant', options[i].el.id);
    if (scroll) options[i].el.scrollIntoView({ block: 'nearest' });
  }
  function pick(i) {
    input.value = options[i].value;
    close();
    if (onPick) onPick();
  }
  function open(all) {
    const typed = input.value.trim().toLowerCase();
    const q = all ? '' : typed;
    const { items, note } = getItems(q);
    // Nothing left to suggest once the field holds the only match.
    if (q && items.length === 1 && items[0].value.toLowerCase() === q) return close();
    options = [];
    const nodes = [];
    let group = '';
    for (const item of items) {
      if (item.group && item.group !== group) nodes.push(h('li', { class: 'combo-group', role: 'presentation' }, item.group));
      group = item.group || '';
      const n = options.length;
      const el = h('li', { role: 'option', id: `${list.id}-${n}`, 'aria-selected': 'false' }, item.kids || item.value);
      // pointerdown, not click, so the field keeps the focus
      el.addEventListener('pointerdown', (e) => { if (e.button === 0) { e.preventDefault(); pick(n); } });
      el.addEventListener('pointermove', () => { if (active !== n) setActive(n, false); });
      options.push({ value: item.value, el });
      nodes.push(el);
    }
    if (!items.length && q && note) nodes.push(h('li', { class: 'combo-note', role: 'presentation' }, note));
    if (!nodes.length) return close();
    list.replaceChildren(...nodes);
    list.hidden = false;
    list.scrollTop = 0;
    input.setAttribute('aria-expanded', 'true');
    const same = options.findIndex((o) => o.value.toLowerCase() === typed);
    // While typing, the best match is ready for Enter if it starts the way the text does.
    setActive(same >= 0 ? same : q && items.length && items[0].rank <= 2 ? 0 : -1, true);
    list.scrollIntoView({ block: 'nearest' });
  }

  input.addEventListener('input', () => open(false));
  input.addEventListener('click', () => { if (!isOpen()) open(true); });
  input.addEventListener('blur', close);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const step = e.key === 'ArrowDown' ? 1 : -1;
      if (!isOpen()) {
        open(true);
        if (active < 0 && options.length) setActive(step > 0 ? 0 : options.length - 1, true);
      } else if (options.length) {
        setActive(active < 0 ? (step > 0 ? 0 : options.length - 1) : (active + step + options.length) % options.length, true);
      }
    } else if (e.key === 'Enter' && isOpen()) {
      e.preventDefault();          // the first Enter settles this field; it does not save the form
      if (active >= 0) pick(active); else close();
    } else if (e.key === 'Escape' && isOpen()) {
      e.preventDefault();          // closes the list, not the dialog
      e.stopPropagation();
      close();
    }
  });
  const toggle = box.querySelector('.combo-toggle');
  if (toggle) {
    toggle.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      input.focus();
      if (isOpen()) close(); else open(true);
    });
  }
  const dialog = input.closest('dialog');
  if (dialog) dialog.addEventListener('cancel', (e) => { if (isOpen()) { e.preventDefault(); close(); } });
  return { open, close };
}

function countBy(key) {
  const counts = new Map();
  for (const acc of state.accounts) counts.set(key(acc), (counts.get(key(acc)) || 0) + 1);
  return counts;
}

function serviceOptions(q) {
  const used = countBy((a) => svcKey(a.service));
  const all = state.services.map((s) => ({ name: s.name, url: s.url }));
  // Names typed on an account that are not in the service list can be chosen again too.
  for (const entry of serviceEntries()) {
    if (!serviceOf(entry.key)) all.push({ name: entry.name, url: serviceUrl(entry.key) });
  }
  const items = [];
  for (const s of all) {
    const n = used.get(svcKey(s.name)) || 0;
    const host = hostOf(s.url);
    let rank = 0;
    if (q) {
      rank = matchRank(s.name, q);
      if (rank < 0 && q.length > 2 && host.includes(q)) rank = 4;
      if (rank < 0) continue;
    }
    items.push({
      value: s.name, rank, n,
      group: q || !used.size ? '' : n ? 'In use' : 'All services',
      kids: [serviceIcon(s.name, s.url), h('span', { class: 'name' }, s.name),
        h('span', { class: 'meta' }, n ? plural(n, 'account', 'accounts') : host)],
    });
  }
  items.sort((a, b) => (q ? a.rank - b.rank || b.n - a.n : (b.n > 0) - (a.n > 0))
    || a.value.localeCompare(b.value));
  return { items, note: 'Not in the list. The name will be saved as typed.' };
}

function textOptions(values, counts, q) {
  const items = [];
  for (const value of values) {
    const rank = q ? matchRank(value, q) : 0;
    if (rank < 0) continue;
    const n = counts.get(value) || 0;
    items.push({ value, rank, kids: [h('span', { class: 'name' }, value),
      n > 0 && h('span', { class: 'meta' }, plural(n, 'account', 'accounts'))] });
  }
  return { items: items.sort((a, b) => a.rank - b.rank) };
}
function projectOptions(q) {
  return textOptions(projectNames(state.accounts).filter(Boolean), countBy((a) => a.project), q);
}
function envOptions(q) {
  const used = countBy((a) => a.env);
  const names = [...ENV_ORDER, ...[...used.keys()].filter((env) => env && !ENV_ORDER.includes(env)).sort()];
  return textOptions(names, used, q);
}

async function saveAccount(e) {
  e.preventDefault();
  const form = $('form-account');
  const body = {};
  for (const field of ['service', 'label', 'project', 'env', 'profile', 'url', 'login', 'notes']) {
    body[field] = form.elements[field].value;
  }
  body.groups = [...$('account-groups-list').querySelectorAll('input:checked')].map((box) => box.value);
  body.tags = parseTags(form.elements.tags.value);
  try {
    if (editingId) await api('PUT', `/api/accounts/${editingId}`, body);
    else await api('POST', '/api/accounts', body);
    $('dlg-account').close();
    await refresh();
  } catch (err) {
    $('account-error').textContent = err.message;
    $('account-error').hidden = false;
  }
}

async function deleteAccount() {
  const acc = state.accounts.find((a) => a.id === editingId);
  if (!acc || !confirm(`Delete ${titleOf(acc)} from the registry? The account itself is not affected.`)) return;
  try {
    await api('DELETE', `/api/accounts/${editingId}`);
    $('dlg-account').close();
    await refresh();
  } catch (err) {
    $('account-error').textContent = err.message;
    $('account-error').hidden = false;
  }
}

// ── Groups ──────────────────────────────────────────────────────────────

function openGroupDialog(group) {
  editingGroupId = group ? group.id : null;
  $('dlg-group-title').textContent = group ? 'Edit group' : 'New group';
  $('group-name').value = group ? group.name : '';
  $('btn-group-delete').hidden = !group;
  $('group-error').hidden = true;

  // Where its lane goes, for when dragging the lane is not an option.
  const others = state.groups.filter((g) => !group || g.id !== group.id);
  $('group-position-field').hidden = !group || !others.length;
  $('group-position').replaceChildren(
    h('option', { value: '0' }, 'First'),
    ...others.map((g, i) => h('option', { value: String(i + 1) }, `After ${g.name}`)));
  $('group-position').value = String(group ? state.groups.indexOf(group) : others.length);

  const list = $('group-accounts');
  list.replaceChildren();
  for (const project of projectNames(state.accounts)) {
    list.append(h('h3', {}, project || 'No project'));
    for (const acc of sortAccounts(state.accounts.filter((a) => a.project === project))) {
      list.append(h('label', {},
        h('input', { type: 'checkbox', value: acc.id, checked: Boolean(group) && acc.groups.includes(group.id) }),
        h('span', { class: 'svc' }, serviceIcon(acc.service, acc.url), titleOf(acc),
          acc.env && h('span', { class: 'badge' + (isProd(acc.env) ? ' prod' : '') }, acc.env)),
        h('span', { class: 'stat' }, identityText(acc.profile))));
    }
  }
  if (!state.accounts.length) {
    list.append(h('div', { class: 'none' }, 'No accounts registered yet. You can fill the group later.'));
  }
  $('dlg-group').showModal();
  $('group-name').focus();
}

async function saveGroup(e) {
  e.preventDefault();
  const body = {
    name: $('group-name').value,
    accounts: [...$('group-accounts').querySelectorAll('input:checked')].map((box) => box.value),
  };
  try {
    const res = editingGroupId
      ? await api('PUT', `/api/groups/${editingGroupId}`, body)
      : await api('POST', '/api/groups', body);
    const ids = state.groups.map((g) => g.id);
    const position = Number($('group-position').value);
    if (editingGroupId && ids.indexOf(editingGroupId) !== position) {
      const rest = ids.filter((id) => id !== editingGroupId);
      rest.splice(position, 0, editingGroupId);
      await saveGroupOrder(rest);
    }
    $('dlg-group').close();
    $('search').value = '';
    query = '';
    nav = { kind: 'group', key: res.group.id };
    saveNav();
    await refresh();
  } catch (err) {
    $('group-error').textContent = err.message;
    $('group-error').hidden = false;
  }
}

async function deleteGroup() {
  const group = groupOf(editingGroupId);
  if (!group || !confirm(`Delete the group “${group.name}”? Its accounts stay in the registry.`)) return;
  try {
    await api('DELETE', `/api/groups/${editingGroupId}`);
    $('dlg-group').close();
    await refresh();
  } catch (err) {
    $('group-error').textContent = err.message;
    $('group-error').hidden = false;
  }
}

// ── Services and tags ───────────────────────────────────────────────────

function showPage(kind, key) {
  $('search').value = '';
  query = '';
  nav = { kind, key };
  saveNav();
  return refresh();
}
function showError(id, err) {
  $(id).textContent = err.message;
  $(id).hidden = false;
}

function openServiceDialog(service, preset) {
  const start = service || preset || {};
  editingServiceId = service ? service.id : null;
  $('dlg-service-title').textContent = service ? 'Edit service' : 'New service';
  $('service-name').value = start.name || '';
  $('service-url').value = start.url || '';
  $('btn-service-delete').hidden = !service;
  $('service-error').hidden = true;
  showServiceNameIcon();
  $('dlg-service').showModal();
  $('service-name').focus();
}

function showServiceNameIcon() {
  showFieldIcon('service-name-icon', $('service-name').value, $('service-url').value);
}

async function saveService(e) {
  e.preventDefault();
  const body = { name: $('service-name').value, url: $('service-url').value };
  try {
    const res = editingServiceId
      ? await api('PUT', `/api/services/${editingServiceId}`, body)
      : await api('POST', '/api/services', body);
    $('dlg-service').close();
    await showPage('service', svcKey(res.service.name));
  } catch (err) {
    showError('service-error', err);
  }
}

async function deleteService() {
  const service = state.services.find((s) => s.id === editingServiceId);
  if (!service || !confirm(`Remove “${service.name}” from your services? Accounts that use it are kept.`)) return;
  try {
    await api('DELETE', `/api/services/${editingServiceId}`);
    $('dlg-service').close();
    await refresh();
  } catch (err) {
    showError('service-error', err);
  }
}

function openTagDialog(tag) {
  editingTag = tag;
  $('tag-name').value = tag;
  $('tag-error').hidden = true;
  $('dlg-tag').showModal();
  $('tag-name').select();
}

async function saveTag(e) {
  e.preventDefault();
  try {
    const res = await api('POST', '/api/tags/rename', { from: editingTag, to: $('tag-name').value });
    $('dlg-tag').close();
    await showPage('tag', res.tag);
  } catch (err) {
    showError('tag-error', err);
  }
}

async function removeTag() {
  const n = state.accounts.filter((a) => a.tags.includes(editingTag)).length;
  if (!confirm(`Remove the tag “${editingTag}” from ${plural(n, 'account', 'accounts')}? The accounts are kept.`)) return;
  try {
    await api('POST', '/api/tags/remove', { name: editingTag });
    $('dlg-tag').close();
    await refresh();
  } catch (err) {
    showError('tag-error', err);
  }
}

// ── Short names for identities ──────────────────────────────────────────

let editingIdentity = '';

function openIdentityDialog(dir) {
  const p = profileOf(dir);
  if (!p) return;
  editingIdentity = dir;
  $('identity-who').textContent = p.email || p.name;
  $('identity-name').value = p.nick || '';
  $('identity-error').hidden = true;
  $('dlg-identity').showModal();
  $('identity-name').select();
}

async function saveIdentity(e) {
  e.preventDefault();
  try {
    await api('POST', '/api/identity', { profile: editingIdentity, name: $('identity-name').value });
    $('dlg-identity').close();
    await refresh();
  } catch (err) {
    showError('identity-error', err);
  }
}

// ── Suggestions from history ────────────────────────────────────────────

async function openDiscover() {
  const list = $('discover-list');
  const err = $('discover-error');
  err.hidden = true;
  list.replaceChildren(h('div', { class: 'none' }, 'Reading Chrome history…'));
  $('btn-discover-add').disabled = true;
  $('dlg-discover').showModal();
  let result;
  try {
    result = await api('POST', '/api/discover');
  } catch (e) {
    list.replaceChildren();
    err.textContent = e.message;
    err.hidden = false;
    return;
  }
  list.replaceChildren();
  const recent = Date.now() / 1000 - 90 * 86400;
  for (const p of state.profiles) {
    const items = result.suggestions.filter((s) => s.profile === p.dir);
    if (!items.length) continue;
    list.append(h('h3', {}, h('span', { class: 'dot', color: colorOf(p.dir) }), identityLong(p.dir)));
    for (const s of items) {
      list.append(h('label', {},
        h('input', {
          type: 'checkbox', checked: s.visits >= 10 && s.last_visit >= recent,
          'data-profile': s.profile, 'data-service': s.service, 'data-url': s.url,
        }),
        h('span', { class: 'svc' }, serviceIcon(s.service, s.url), s.service),
        h('span', { class: 'stat' }, `${s.visits} visits · last ${daysAgo(s.last_visit)}`)));
    }
  }
  if (!list.children.length) {
    list.append(h('div', { class: 'none' }, 'Nothing new to suggest.'));
  } else {
    $('btn-discover-add').disabled = false;
  }
  if (result.skipped.length) {
    err.textContent = `Could not read history for: ${result.skipped.map((s) => identityText(s.profile)).join(', ')}.`;
    err.hidden = false;
  }
}

async function addDiscovered(e) {
  e.preventDefault();
  const picked = [...document.querySelectorAll('#discover-list input:checked')].map((box) => ({
    service: box.dataset.service, profile: box.dataset.profile, url: box.dataset.url,
    label: '', project: '', env: '', login: '', notes: '',
  }));
  if (!picked.length) { $('dlg-discover').close(); return; }
  try {
    await api('POST', '/api/accounts', { accounts: picked });
    $('dlg-discover').close();
    await refresh();
    toast(`Added ${plural(picked.length, 'account', 'accounts')}. Edit each one to set its project, environment and groups.`);
  } catch (err) {
    $('discover-error').textContent = err.message;
    $('discover-error').hidden = false;
  }
}

// ── Export and import ───────────────────────────────────────────────────

let importData = null;   // parsed contents of the chosen file
let importCheck = 0;     // only the answer to the latest preview is shown

function importMode() {
  return $('form-import').elements.mode.value === 'replace';
}

function openImportDialog() {
  $('form-import').reset();
  importData = null;
  importCheck += 1;
  $('import-summary').hidden = true;
  $('import-error').hidden = true;
  $('btn-import-run').disabled = true;
  $('dlg-import').showModal();
}

function importSummary(report) {
  const { accounts, groups, services, removed } = report;
  const names = report.identities || { added: 0, existing: 0 };
  const lines = [];
  if (removed && (removed.accounts || removed.groups || removed.services)) {
    lines.push(h('p', { class: 'warn' },
      `Removes what is here now: ${plural(removed.accounts, 'account', 'accounts')}, `
      + `${plural(removed.groups, 'group', 'groups')} and ${plural(removed.services, 'service', 'services')}. `
      + 'A copy is saved first.'));
  }
  lines.push(h('p', {}, h('b', {}, `${plural(accounts.added, 'account', 'accounts')} to add`),
    accounts.duplicates ? `, ${accounts.duplicates} already here` : '',
    accounts.skipped.length ? `, ${accounts.skipped.length} cannot be imported` : '', '.'));
  if (accounts.skipped.length) {
    lines.push(h('ul', {}, accounts.skipped.map((item) => h('li', {}, h('b', {}, item.title), ` — ${item.reason}`))));
  }
  lines.push(h('p', {},
    `${plural(groups.added, 'group', 'groups')} to add`, groups.existing ? `, ${groups.existing} already here` : '',
    `. ${plural(services.added, 'service', 'services')} to add`,
    services.existing ? `, ${services.existing} already here or built in` : '', '.'));
  if (names.added || names.existing) {
    lines.push(h('p', {}, `${plural(names.added, 'short name', 'short names')} for identities to add`,
      names.existing ? `, ${names.existing} already set here` : '', '.'));
  }
  return lines;
}

// Ask the server what the import would do, without changing anything.
async function previewImport() {
  const check = ++importCheck;
  $('btn-import-run').disabled = true;
  $('import-summary').hidden = true;
  $('import-error').hidden = true;
  if (!importData) return;
  try {
    const { report } = await api('POST', '/api/import', { data: importData, replace: importMode(), dry_run: true });
    if (check !== importCheck) return;
    $('import-summary').replaceChildren(...importSummary(report));
    $('import-summary').hidden = false;
    const changes = report.accounts.added + report.groups.added + report.services.added
      + ((report.identities || {}).added || 0);
    $('btn-import-run').disabled = !changes && !importMode();
  } catch (err) {
    if (check === importCheck) showError('import-error', err);
  }
}

async function chooseImportFile() {
  const file = $('import-file').files[0];
  importData = null;
  if (file) {
    try {
      if (file.size > 2000000) throw new Error('This file is larger than 2 MB.');
      let text;
      try {
        text = await file.text();
      } catch {
        throw new Error('This file could not be read.');
      }
      try {
        importData = JSON.parse(text);
      } catch {
        throw new Error('This file is not valid JSON.');
      }
    } catch (err) {
      importCheck += 1;
      $('import-summary').hidden = true;
      $('btn-import-run').disabled = true;
      return showError('import-error', err);
    }
  }
  return previewImport();
}

async function runImport(e) {
  e.preventDefault();
  if (!importData) return;
  const replace = importMode();
  const here = state.accounts.length + state.groups.length + state.services.filter((s) => s.id).length;
  if (replace && here && !confirm('Replace everything here with the contents of this file? A copy of what is here now is saved first.')) return;
  try {
    const { report } = await api('POST', '/api/import', { data: importData, replace });
    $('dlg-import').close();
    await refresh();
    const copy = report.backup ? ` The previous registry is in ${report.backup.split('/').pop()}.` : '';
    toast(`Imported ${plural(report.accounts.added, 'account', 'accounts')}, `
      + `${plural(report.groups.added, 'group', 'groups')} and ${plural(report.services.added, 'service', 'services')}.${copy}`);
  } catch (err) {
    showError('import-error', err);
  }
}

// ── Wiring ──────────────────────────────────────────────────────────────

$('search').addEventListener('input', (e) => { query = e.target.value.trim(); selected = 0; navigated = false; render(); });
$('btn-add').addEventListener('click', () => openAccountDialog(null));
$('btn-discover').addEventListener('click', openDiscover);
$('form-account').addEventListener('submit', saveAccount);
$('form-account').elements.service.addEventListener('input', fillPresetUrl);
$('form-account').elements.url.addEventListener('input', () => {
  showFieldIcon('account-service-icon', $('form-account').elements.service.value, $('form-account').elements.url.value);
});
const serviceCombo = makeCombo($('form-account').elements.service, serviceOptions, fillPresetUrl);
makeCombo($('form-account').elements.project, projectOptions);
makeCombo($('form-account').elements.env, envOptions);
$('service-name').addEventListener('input', showServiceNameIcon);
$('service-url').addEventListener('input', showServiceNameIcon);
$('btn-delete').addEventListener('click', deleteAccount);
$('form-group').addEventListener('submit', saveGroup);
$('btn-group-delete').addEventListener('click', deleteGroup);
$('form-account').elements.tags.addEventListener('input', syncTagPicks);
$('form-service').addEventListener('submit', saveService);
$('btn-service-delete').addEventListener('click', deleteService);
$('form-tag').addEventListener('submit', saveTag);
$('form-identity').addEventListener('submit', saveIdentity);
$('btn-tag-remove').addEventListener('click', removeTag);
$('form-discover').addEventListener('submit', addDiscovered);
$('btn-import').addEventListener('click', openImportDialog);
$('import-file').addEventListener('change', chooseImportFile);
for (const radio of $('form-import').elements.mode) radio.addEventListener('change', previewImport);
$('form-import').addEventListener('submit', runImport);
$('btn-export').addEventListener('click', () => toast('Export file downloaded. It is plain text, not encrypted.'));
// A rejected save shows its reason until the form is changed.
for (const id of ['form-account', 'form-group', 'form-service', 'form-tag', 'form-identity']) {
  $(id).addEventListener('input', () => { $(id).querySelector('.form-error').hidden = true; });
}
for (const b of document.querySelectorAll('[data-close]')) {
  b.addEventListener('click', () => b.closest('dialog').close());
}

document.addEventListener('keydown', (e) => {
  if (document.querySelector('dialog[open]')) return;
  const search = $('search');
  const inSearch = document.activeElement === search;
  const tag = document.activeElement && document.activeElement.tagName;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    if (!visibleIds.length) return;
    e.preventDefault();
    if (!inSearch) search.focus();
    if (query || navigated) selected = (selected + (e.key === 'ArrowDown' ? 1 : -1) + visibleIds.length) % visibleIds.length;
    navigated = true;
    markSelected(true);
  } else if (e.key === 'Enter' && inSearch) {
    e.preventDefault();
    if (visibleIds.length && (query || navigated)) openAccount(visibleIds[selected], e.shiftKey);
  } else if (e.key === 'Escape') {
    search.value = ''; query = ''; selected = 0; navigated = false; render(); search.focus();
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
