// @ts-check
// Rules that need no page and no server: given values, they answer. This file imports
// nothing and touches no document, so `node --test` runs it as it is.

/** @import { Account, IconHit } from './types.js' */

export const ENV_ORDER = ['production', 'staging', 'lab'];

/**
 * @param {number} n
 * @param {string} one
 * @param {string} many
 */
export function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}

/**
 * The form of a service name that two spellings of it share.
 * @param {string} name
 */
export function svcKey(name) {
  return name.trim().toLowerCase();
}

/** @param {Pick<Account, 'service' | 'label'>} acc */
export function titleOf(acc) {
  return acc.service + (acc.label ? ` · ${acc.label}` : '');
}

/** @param {string} [env] */
export function isProd(env) {
  return /^prod/.test(env || '');
}

/**
 * A name as the bundled icons are listed: lower case, letters and digits only.
 * @param {string} text
 */
export function iconKey(text) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, '');
}

/**
 * @param {string} url
 * @returns {string} the host in lower case, '' when the text is not an address
 */
export function hostOf(url) {
  try { return new URL(url).hostname.toLowerCase(); } catch { return ''; }
}

/**
 * A brand colour that would vanish into the page is drawn in the text colour ("ink"),
 * and a dark or light one is adjusted by the theme ("deep", "pale").
 * @param {string} hex  six hex digits
 * @returns {'ink' | 'deep' | 'pale' | ''}
 */
export function iconTone(hex) {
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  if (lum < 0.03 || lum > 0.92) return 'ink';
  return lum < 0.14 ? 'deep' : lum > 0.55 ? 'pale' : '';
}

/**
 * Where the icon for a service comes from: a bundled brand icon for a known name,
 * else the site icon Chrome saved for one of the hosts, else nothing.
 * @param {string} name
 * @param {string[]} hosts      the service's own host, then the account's; '' where unknown
 * @param {Record<string, string>} names  the bundled icons: name reduced by iconKey → slug
 * @param {string[]} siteIcons  hosts that have a site icon
 * @returns {IconHit | null}
 */
export function pickIcon(name, hosts, names, siteIcons) {
  const exact = names[iconKey(name)];
  if (exact) return { slug: exact };
  for (const host of hosts) {
    if (host && siteIcons.includes(host)) return { host };
  }
  // “GitHub Enterprise” still gets the GitHub icon.
  const words = name.toLowerCase().split(/[\s\-–—:/()]+/).filter(Boolean);
  for (let n = words.length - 1; n > 0; n -= 1) {
    const lead = iconKey(words.slice(0, n).join(''));
    if (lead.length > 2 && names[lead]) return { slug: names[lead] };
  }
  return null;
}

/**
 * @param {number} unix  when the account was last opened, 0 for never
 * @param {number} [now] Unix seconds
 */
export function ago(unix, now = Date.now() / 1000) {
  if (!unix) return 'never opened';
  const s = Math.max(0, now - unix);
  if (s < 60) return 'opened just now';
  if (s < 3600) return `opened ${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `opened ${Math.floor(s / 3600)} h ago`;
  const d = Math.floor(s / 86400);
  return d === 1 ? 'opened yesterday' : `opened ${d} days ago`;
}

/**
 * @param {number} unix
 * @param {number} [now] Unix seconds
 */
export function daysAgo(unix, now = Date.now() / 1000) {
  if (!unix) return 'unknown';
  const d = Math.floor((now - unix) / 86400);
  return d <= 0 ? 'today' : d === 1 ? 'yesterday' : `${d} days ago`;
}

/**
 * Whether every word of the search is somewhere in the texts.
 * @param {string} query
 * @param {(string | undefined)[]} texts
 */
export function matchesQuery(query, texts) {
  const hay = texts.join(' ').toLowerCase();
  return query.toLowerCase().split(/\s+/).filter(Boolean).every((t) => hay.includes(t));
}

/**
 * By service, then by account name. The list given is left as it is.
 * @param {Account[]} list
 */
export function sortAccounts(list) {
  return list.slice().sort((a, b) =>
    a.service.localeCompare(b.service) || a.label.localeCompare(b.label));
}

/**
 * The projects of these accounts in alphabetical order, “no project” ('') last.
 * @param {Account[]} list
 */
export function projectNames(list) {
  return [...new Set(list.map((a) => a.project))]
    .sort((a, b) => Number(a === '') - Number(b === '') || a.localeCompare(b));
}

/** @param {Account[]} list */
export function tagNames(list) {
  return [...new Set(list.flatMap((a) => a.tags))].sort((a, b) => a.localeCompare(b));
}

/**
 * The tags typed in the Tags field: lower case, single spaces, each one once.
 * @param {string} text
 */
export function parseTags(text) {
  return [...new Set(text.split(',').map((t) => t.trim().toLowerCase().replace(/\s+/g, ' ')).filter(Boolean))];
}

/**
 * Split a row of weights into `count` runs, in order, so that the heaviest run is as light
 * as it can be. Returns how many weights each run takes.
 * @param {number[]} weights
 * @param {number} count  at most weights.length
 * @returns {number[]}
 */
export function partition(weights, count) {
  const total = [0];
  for (const w of weights) total.push(total[total.length - 1] + w);
  /** @type {number[][]} */
  const best = [];      // best[j][i]: the heaviest run when the first i weights make j runs
  /** @type {number[][]} */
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

/**
 * How well a name answers what was typed: 0 the same, 1 starts with it, 2 a word in it
 * starts with it, 3 it is somewhere inside; -1 is no match.
 * @param {string} text
 * @param {string} q  what was typed, in lower case
 */
export function matchRank(text, q) {
  const t = text.toLowerCase();
  if (t === q) return 0;
  if (t.startsWith(q)) return 1;
  if (t.split(/[^\p{L}\p{N}]+/u).some((word) => word.startsWith(q))) return 2;
  return q.length > 1 && t.includes(q) ? 3 : -1;
}
