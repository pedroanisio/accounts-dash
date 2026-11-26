// Accounts tab helper.
//
// The dashboard opens an account through a short-lived address on this computer
// (http://127.0.0.1:<port>/accounts-dash/go/<account>?t=<ticket>). rules.json marks
// that request so the dashboard knows this helper is here and leaves the new tab
// empty. This script then asks the dashboard which account it was, and either
// switches to a tab already on that site and closes the empty one, or loads the
// account in the empty tab: its own address, or the one the dashboard says it is opened
// through. Tab addresses are compared here and are never sent anywhere.
// @ts-check
'use strict';

const GO = /^\/accounts-dash\/go\/([0-9a-f]{1,32})$/;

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

/** @param {chrome.webNavigation.Details} details  the navigation to the dashboard's short-lived address */
async function handle(details) {
  if (details.frameId !== 0) return;
  const nav = new URL(details.url);
  const match = GO.exec(nav.pathname);
  const ticket = nav.searchParams.get('t');
  if (!match || !ticket) return;

  const res = await fetch(`${nav.origin}/api/go/${match[1]}?t=${encodeURIComponent(ticket)}&v=2`, {
    headers: { 'X-Accounts-Dash-Helper': '1' }, cache: 'no-store',
  });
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

  /** @type {chrome.tabs.Tab | null} */
  let best = null;
  let bestScore = 0;
  for (const tab of await chrome.tabs.query({})) {
    if (tab.id === details.tabId || tab.incognito) continue;
    const score = rank(tab.url || tab.pendingUrl || '', target, info.strict === true);
    if (score > bestScore || (score && score === bestScore && (tab.lastAccessed || 0) > (best?.lastAccessed || 0))) {
      best = tab;
      bestScore = score;
    }
  }
  if (!best) {
    await chrome.tabs.update(details.tabId, { url: start.href });
    return;
  }
  await chrome.tabs.update(best.id, { active: true });
  await chrome.windows.update(best.windowId, { focused: true });
  await chrome.tabs.remove(details.tabId);
}

chrome.webNavigation.onBeforeNavigate.addListener(
  (details) => { handle(details).catch((err) => console.warn('Accounts tab helper:', err)); },
  { url: [{ hostEquals: '127.0.0.1', pathPrefix: '/accounts-dash/go/' }] },
);
