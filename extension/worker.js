// Accounts tab helper.
//
// The dashboard opens an account through a short-lived address on this computer
// (http://127.0.0.1:<port>/accounts-dash/go/<account>?t=<ticket>). rules.json marks
// that request so the dashboard knows this helper is here and leaves the new tab
// empty. This script then asks the dashboard which account it was, and either
// switches to a tab already on that site and closes the empty one, or loads the
// account in the empty tab: its own address, or the one the dashboard says it is opened
// through. Tab addresses are compared here and are never sent anywhere.
//
// Some sites hold several accounts under one sign-in and switch between them on the
// page. For an account that names itself in such a site's list, the helper then picks
// it there: see SITES. It does so only on a site it was allowed on, which a click on
// its icon asks for, and it tells the dashboard no more than how that went.
// @ts-check
'use strict';

const GO = /^\/accounts-dash\/go\/([0-9a-f]{1,32})$/;
const VERSION = 3;              // tells the dashboard what this helper can do
const MARK = { headers: { 'X-Accounts-Dash-Helper': '1' }, cache: /** @type {const} */ ('no-store') };

const LOAD_WAIT = 15000;        // for a new tab to load the site, in milliseconds
const PAGE_WAIT = 10000;        // for the site's control to show in a page that just loaded
const TAB_WAIT = 3000;          // the same, in a tab that was already open
const LOOK_EVERY = 2000;        // after picking an account: how often to look whether the page shows it,
const LOOKS = 6;                // and how many times

/**
 * @typedef {object} Site
 * @property {string} origin  the pages the helper must be allowed on
 * @property {(url: URL) => boolean} listsAccounts  whether a page at this address shows the control
 * @property {(name: string, wait: number, act: boolean) => Promise<string>} switchTo  runs in the page
 */

/** The sites the helper can switch accounts on, by host. @type {Record<string, Site>} */
const SITES = {
  'www.instagram.com': {
    origin: 'https://www.instagram.com/*',
    listsAccounts: (url) => url.pathname === '/',     // the start page: the account in use, with "Switch" beside it
    switchTo: switchInstagram,
  },
};

/**
 * Runs in an Instagram page: makes `name` the account in use, through the page's own
 * "Switch" control and the list of accounts it opens. Chrome copies this function's text
 * into the page, so it uses nothing from the rest of this file. It finds things by the
 * words on them, which is all that is known of the page; it reads nothing else.
 * @param {string} name   the account's user name, in lower case
 * @param {number} wait   how long to look for the control, in milliseconds
 * @param {boolean} act   false: only say whether it is the account in use
 * @returns {Promise<string>}  'already', 'other' (without act), 'chosen', 'no-control', 'no-list' or 'not-listed'
 */
async function switchInstagram(name, wait, act) {
  /** @param {Element} el */
  const textOf = (el) => (el.textContent || '').trim().toLowerCase();
  /**
   * The innermost visible elements whose whole text is `wanted`.
   * @param {ParentNode} root
   * @param {string} wanted
   */
  const withText = (root, wanted) => [...root.querySelectorAll('*')].filter((el) => textOf(el) === wanted
    && el.getClientRects().length > 0 && ![...el.children].some((child) => textOf(child) === wanted));
  /**
   * @template T
   * @param {() => T} find
   * @param {number} ms
   */
  const until = async (find, ms) => {
    const end = Date.now() + ms;
    for (;;) {
      const found = find();
      if (found || Date.now() >= end) return found;
      await new Promise((resolve) => { setTimeout(resolve, 150); });
    }
  };

  const control = await until(() => withText(document, 'switch')[0], wait);
  if (!control) return 'no-control';
  // The account in use is named beside the control: in the smallest box around it that says more.
  let row = control;
  while (row.parentElement && textOf(row) === 'switch') row = row.parentElement;
  if (withText(row, name).length) return 'already';
  if (!act) return 'other';

  /** @type {HTMLElement} */ (control).click();
  const lists = () => [...document.querySelectorAll('[role="dialog"]')];
  const entry = await until(() => lists().flatMap((list) => withText(list, name))[0], 5000);
  if (!entry) return lists().length ? 'not-listed' : 'no-list';    // the list stays open, to pick by hand
  /** @type {HTMLElement} */ (entry).click();
  return 'chosen';
}

/**
 * How well a tab answers for an account.
 * 2: the tab is on the account's own address; 1: same site; 0: not a match.
 * @param {string} tabUrl
 * @param {URL} target  the account's address
 * @param {boolean} strict  only a tab on the account's own address counts
 */
function rank(tabUrl, target, strict) {
  let url;
  try { url = new URL(tabUrl); } catch { return 0; }
  if (url.host !== target.host) return 0;         // the port counts too
  const base = target.pathname.replace(/\/+$/, '');
  const under = url.pathname === base || url.pathname.startsWith(`${base}/`);
  const params = [...target.searchParams].every(([k, v]) => url.searchParams.get(k) === v);
  if (under && params) return 2;
  // With two accounts on one site in this profile, only an exact tab will do.
  return strict ? 0 : 1;
}

/** @param {number} ms */
const sleep = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

/**
 * Resolves once the tab has loaded a page of this host: true, or false when it has not in time.
 * @param {number} tabId
 * @param {string} host
 * @returns {Promise<boolean>}
 */
function loaded(tabId, host) {
  return new Promise((resolve) => {
    /** @param {boolean} arrived */
    const done = (arrived) => {
      clearTimeout(timer);
      chrome.tabs.onUpdated.removeListener(seen);
      resolve(arrived);
    };
    /** @type {(id: number, change: { status?: string }, tab: chrome.tabs.Tab) => void} */
    const seen = (id, change, tab) => {
      if (id === tabId && change.status === 'complete' && URL.canParse(tab.url || '') && new URL(tab.url || '').host === host) done(true);
    };
    const timer = setTimeout(() => done(false), LOAD_WAIT);
    chrome.tabs.onUpdated.addListener(seen);
  });
}

/**
 * Run a site's own steps in a tab that shows it.
 * @param {number} tabId
 * @param {Site} site
 * @param {string} name
 * @param {number} wait
 * @param {boolean} act
 */
async function inPage(tabId, site, name, wait, act) {
  const [frame] = await chrome.scripting.executeScript({ target: { tabId }, func: site.switchTo, args: [name, wait, act] });
  return typeof frame?.result === 'string' ? frame.result : 'failed';
}

/**
 * Make `name` the account in use in a tab on the site's page. Returns how it went.
 * @param {number} tabId
 * @param {Site} site
 * @param {string} name
 * @param {number} wait  how long to look for the site's control
 */
async function switchAccount(tabId, site, name, wait) {
  try {
    const outcome = await inPage(tabId, site, name, wait, true);
    if (outcome !== 'chosen') return outcome;
    // The site loads its page again for the other account. Look until it shows that account.
    for (let look = 0; look < LOOKS; look += 1) {
      await sleep(LOOK_EVERY);
      const now = await inPage(tabId, site, name, 0, false).catch(() => '');    // fails while the page is loading
      if (now === 'already') return 'switched';
    }
    return 'unconfirmed';
  } catch (err) {
    console.warn('Accounts tab helper:', err);
    return 'failed';
  }
}

/**
 * Tell the dashboard how switching went, for its log, and mark the icon when a click on it is what is missing.
 * @param {string} dashboard  the dashboard's origin
 * @param {string} id         the account
 * @param {string} ticket
 * @param {string} outcome
 */
async function report(dashboard, id, ticket, outcome) {
  await chrome.action.setBadgeText({ text: outcome === 'not-allowed' ? '!' : '' });
  await fetch(`${dashboard}/api/go-outcome/${id}?t=${encodeURIComponent(ticket)}&outcome=${outcome}`, MARK);
}

/** @param {chrome.webNavigation.Details} details  the navigation to the dashboard's short-lived address */
async function handle(details) {
  if (details.frameId !== 0) return;
  const nav = new URL(details.url);
  const match = GO.exec(nav.pathname);
  const ticket = nav.searchParams.get('t');
  if (!match || !ticket) return;

  const res = await fetch(`${nav.origin}/api/go/${match[1]}?t=${encodeURIComponent(ticket)}&v=${VERSION}`, MARK);
  if (res.status === 409) {           // the dashboard opened a tab itself: it gave up waiting, or this helper is too old
    await chrome.tabs.remove(details.tabId);
    return;
  }
  if (!res.ok) return;
  const info = await res.json();
  if (info.app !== 'accounts-dash' || typeof info.url !== 'string') return;
  const target = new URL(info.url);
  if (target.protocol !== 'https:' && target.protocol !== 'http:') return;
  // Where a new tab starts: the account's address, or the one it is opened through.
  const start = typeof info.start === 'string' ? new URL(info.start) : target;
  if (start.protocol !== 'https:' && start.protocol !== 'http:') return;
  // The account to pick in the site's own list, where the helper knows how.
  const name = typeof info.switch_to === 'string' ? info.switch_to.trim().replace(/^@/, '').toLowerCase() : '';
  const site = name && Object.hasOwn(SITES, target.host) ? SITES[target.host] : null;
  const allowed = site ? await chrome.permissions.contains({ origins: [site.origin] }) : false;

  /** @type {chrome.tabs.Tab | null} */
  let best = null;
  let bestScore = 0;
  for (const tab of await chrome.tabs.query({})) {
    if (tab.id === details.tabId || tab.incognito) continue;
    const url = tab.url || tab.pendingUrl || '';
    // To switch accounts, only a tab on the page that shows the site's control will do.
    if (site && !(URL.canParse(url) && site.listsAccounts(new URL(url)))) continue;
    const score = rank(url, target, info.strict === true);
    if (score > bestScore || (score && score === bestScore && (tab.lastAccessed || 0) > (best?.lastAccessed || 0))) {
      best = tab;
      bestScore = score;
    }
  }
  if (!best) {
    const arrived = site && allowed ? loaded(details.tabId, target.host) : null;
    await chrome.tabs.update(details.tabId, { url: start.href });
    if (!site) return;
    await report(nav.origin, match[1], ticket, !arrived ? 'not-allowed'
      : !await arrived ? 'not-loaded' : await switchAccount(details.tabId, site, name, PAGE_WAIT));
    return;
  }
  await chrome.tabs.update(best.id, { active: true });
  await chrome.windows.update(best.windowId, { focused: true });
  await chrome.tabs.remove(details.tabId);
  if (!site || best.id === undefined) return;
  // A tab Chrome had put to sleep loads its page again now that it is shown.
  const wait = best.discarded || best.status === 'loading' ? PAGE_WAIT : TAB_WAIT;
  await report(nav.origin, match[1], ticket, allowed ? await switchAccount(best.id, site, name, wait) : 'not-allowed');
}

chrome.webNavigation.onBeforeNavigate.addListener(
  (details) => { handle(details).catch((err) => console.warn('Accounts tab helper:', err)); },
  { url: [{ hostEquals: '127.0.0.1', pathPrefix: '/accounts-dash/go/' }] },
);

// A click on the helper's icon asks Chrome to allow it on the sites in SITES. Chrome only
// lets an extension ask from a click, and asks the person nothing for a site already allowed.
chrome.action.onClicked.addListener(() => {
  chrome.permissions.request({ origins: Object.values(SITES).map((site) => site.origin) })
    .then((granted) => (granted ? chrome.action.setBadgeText({ text: '' }) : undefined))
    .catch((err) => console.warn('Accounts tab helper:', err));
});
