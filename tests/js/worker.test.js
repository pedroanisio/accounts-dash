// @ts-check
// The tab helper, extension/worker.js, run outside Chrome: the script is loaded as Chrome
// loads it, with stand-ins for the extension API and for the dashboard's answer.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const SOURCE = readFileSync(new URL('../../extension/worker.js', import.meta.url), 'utf8');
const GO = 'http://127.0.0.1:8377/accounts-dash/go/ab12?t=ticket%2F1';

/**
 * @param {object} [options]
 * @param {object[]} [options.tabs]     the tabs Chrome has open
 * @param {number} [options.status]     what the dashboard answers with
 * @param {object} [options.answer]
 * @param {boolean} [options.allowed]   whether the helper was allowed on the account's site
 * @param {boolean} [options.loads]     whether a tab given an address finishes loading it
 * @param {(string | Error)[]} [options.page]  what the steps run in a page say, one after the other
 */
function helper({
  tabs = [], status = 200, answer = { app: 'accounts-dash', url: 'https://github.com/acme', strict: false },
  allowed = true, loads = true, page = [],
} = {}) {
  /** @type {string[]} */
  const calls = [];
  /** @type {{ listener?: (details: object) => void, filter?: object, clicked?: () => void }} */
  const registered = {};
  /** @type {Set<(id: number, change: object, tab: object) => void>} */
  const watching = new Set();
  // Time does not pass here: a timer fires at once, unless it was cleared first, and moves the clock by its wait.
  let now = 0;
  /** @type {Set<object>} */
  const timers = new Set();
  const context = vm.createContext({
    URL,
    Date: { now: () => now },
    setTimeout: (/** @type {() => void} */ fire, /** @type {number} */ ms) => {
      const timer = {};
      timers.add(timer);
      setImmediate(() => { if (timers.delete(timer)) { now += ms; fire(); } });
      return timer;
    },
    clearTimeout: (/** @type {object} */ timer) => { timers.delete(timer); },
    console: { warn: (/** @type {unknown[]} */ ...args) => calls.push(`warn ${args.join(' ')}`) },
    fetch: async (/** @type {string} */ url, /** @type {{ headers: object, cache: string }} */ options) => {
      calls.push(`fetch ${url} ${JSON.stringify(options)}`);
      return { status, ok: status >= 200 && status < 300, json: async () => answer };
    },
    chrome: {
      tabs: {
        query: async () => tabs,
        update: async (/** @type {number} */ id, /** @type {{ url?: string }} */ change) => {
          calls.push(`tabs.update ${id} ${JSON.stringify(change)}`);
          if (change.url && loads) for (const seen of [...watching]) seen(id, { status: 'complete' }, { url: change.url });
        },
        remove: async (/** @type {number} */ id) => { calls.push(`tabs.remove ${id}`); },
        onUpdated: {
          addListener: (/** @type {(id: number, change: object, tab: object) => void} */ seen) => { watching.add(seen); },
          removeListener: (/** @type {(id: number, change: object, tab: object) => void} */ seen) => { watching.delete(seen); },
        },
      },
      windows: {
        update: async (/** @type {number} */ id, /** @type {object} */ change) => { calls.push(`windows.update ${id} ${JSON.stringify(change)}`); },
      },
      webNavigation: {
        onBeforeNavigate: {
          addListener: (/** @type {(details: object) => void} */ listener, /** @type {object} */ filter) => {
            Object.assign(registered, { listener, filter });
          },
        },
      },
      permissions: {
        contains: async (/** @type {object} */ wanted) => { calls.push(`permissions.contains ${JSON.stringify(wanted)}`); return allowed; },
        request: async (/** @type {object} */ wanted) => { calls.push(`permissions.request ${JSON.stringify(wanted)}`); return allowed; },
      },
      scripting: {
        executeScript: async (/** @type {{ target: { tabId: number }, func: Function, args: unknown[] }} */ { target, func, args }) => {
          calls.push(`page ${target.tabId} ${func.name} ${JSON.stringify(args)}`);
          const said = page.shift();
          if (said instanceof Error) throw said;
          return [{ result: said }];
        },
      },
      action: {
        setBadgeText: async (/** @type {{ text: string }} */ { text }) => { calls.push(`badge “${text}”`); },
        onClicked: { addListener: (/** @type {() => void} */ clicked) => { registered.clicked = clicked; } },
      },
    },
  });
  vm.runInContext(SOURCE, context, { filename: 'worker.js' });
  return {
    calls, registered, context, watching,
    /** @type {(tabUrl: string, target: URL, strict: boolean) => number} */
    rank: context.rank,
    /** @type {(details: { tabId: number, frameId: number, url: string }) => Promise<void>} */
    handle: context.handle,
    /** @type {(name: string, wait: number, act: boolean) => Promise<string>} */
    switchInstagram: context.switchInstagram,
  };
}

const MARK = '{"headers":{"X-Accounts-Dash-Helper":"1"},"cache":"no-store"}';
const ASKED = `fetch http://127.0.0.1:8377/api/go/ab12?t=ticket%2F1&v=3 ${MARK}`;
const said = (/** @type {string} */ outcome) => `fetch http://127.0.0.1:8377/api/go-outcome/ab12?t=ticket%2F1&outcome=${outcome} ${MARK}`;
const tab = (/** @type {object} */ fields) => ({ id: 1, windowId: 10, url: 'https://github.com/acme', incognito: false, lastAccessed: 100, ...fields });

test('a tab on the account’s own address counts for more than one on the same site', () => {
  const { rank } = helper();
  const target = new URL('https://github.com/acme/?tab=repos');
  assert.equal(rank('https://github.com/acme?tab=repos', target, false), 2);
  assert.equal(rank('https://github.com/acme/widgets?tab=repos&page=2', target, false), 2);
  assert.equal(rank('https://github.com/acme', target, false), 1, 'the address has a parameter this tab lacks');
  assert.equal(rank('https://github.com/acme-corp?tab=repos', target, false), 1, 'another path that starts the same');
  assert.equal(rank('https://github.com/other', target, false), 1);
  assert.equal(rank('https://github.com/other', target, true), 0, 'with two accounts on the site only an exact tab will do');
  assert.equal(rank('https://github.com/acme?tab=repos', target, true), 2);
  assert.equal(rank('https://gist.github.com/acme?tab=repos', target, false), 0);
  assert.equal(rank('https://github.com:8443/acme?tab=repos', target, false), 0, 'the port counts too');
  assert.equal(rank('', target, false), 0);
  assert.equal(rank('chrome://newtab/', target, false), 0);
});

test('it listens only for the dashboard’s own short-lived address', () => {
  const { registered } = helper();
  assert.deepEqual(JSON.parse(JSON.stringify(registered.filter)), { url: [{ hostEquals: '127.0.0.1', pathPrefix: '/accounts-dash/go/' }] });
  assert.equal(typeof registered.listener, 'function');
});

test('a navigation that is not an account being opened is left alone', async () => {
  for (const details of [
    { tabId: 7, frameId: 3, url: GO },                                                 // inside a frame
    { tabId: 7, frameId: 0, url: 'http://127.0.0.1:8377/accounts-dash/go/ab12' },      // no ticket
    { tabId: 7, frameId: 0, url: 'http://127.0.0.1:8377/accounts-dash/go/AB12?t=x' },  // not an account id
    { tabId: 7, frameId: 0, url: 'http://127.0.0.1:8377/accounts-dash/go/ab12/more?t=x' },
    { tabId: 7, frameId: 0, url: 'http://127.0.0.1:8377/?t=x' },
  ]) {
    const { calls, handle } = helper({ tabs: [tab({})] });
    await handle(details);
    assert.deepEqual(calls, [], details.url);
  }
});

test('with no tab on the site, the account loads in the new tab', async () => {
  const { calls, handle } = helper({ tabs: [tab({ url: 'https://gitlab.com/acme' }), tab({ id: 7, url: GO })] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, 'tabs.update 7 {"url":"https://github.com/acme"}']);
});

test('a tab already on the account is shown and the new tab is closed', async () => {
  const { calls, handle } = helper({ tabs: [tab({ id: 2, url: 'https://github.com/other' }), tab({ id: 3, windowId: 30 })] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, 'tabs.update 3 {"active":true}', 'windows.update 30 {"focused":true}', 'tabs.remove 7']);
});

test('of two tabs that fit equally well, the one used last is shown', async () => {
  const { calls, handle } = helper({ tabs: [tab({ id: 2, lastAccessed: 50 }), tab({ id: 3, lastAccessed: 900 }), tab({ id: 4 })] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.equal(calls[1], 'tabs.update 3 {"active":true}');
});

test('private tabs and the new tab itself are never chosen', async () => {
  const { calls, handle } = helper({ tabs: [tab({ id: 2, incognito: true }), tab({ id: 7 })] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, 'tabs.update 7 {"url":"https://github.com/acme"}']);
});

test('when the dashboard asks for an exact tab, a tab elsewhere on the site does not count', async () => {
  const answer = { app: 'accounts-dash', url: 'https://github.com/acme', strict: true };
  const { calls, handle } = helper({ tabs: [tab({ id: 2, url: 'https://github.com/other' })], answer });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, 'tabs.update 7 {"url":"https://github.com/acme"}']);
});

test('an account that is opened through another address starts there, and its own address is what tabs are compared with', async () => {
  const answer = { app: 'accounts-dash', url: 'https://site.example/four', start: 'https://id.example/switch?to=4', strict: true };
  const fresh = helper({ tabs: [tab({ id: 2, url: 'https://id.example/switch?to=4' }), tab({ id: 3, url: 'https://site.example/five' })], answer });
  await fresh.handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(fresh.calls, [ASKED, 'tabs.update 7 {"url":"https://id.example/switch?to=4"}']);
  const open = helper({ tabs: [tab({ id: 3, windowId: 30, url: 'https://site.example/four/videos' })], answer });
  await open.handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(open.calls, [ASKED, 'tabs.update 3 {"active":true}', 'windows.update 30 {"focused":true}', 'tabs.remove 7']);
});

test('when the dashboard gave up waiting, the empty tab is closed', async () => {
  const { calls, handle } = helper({ tabs: [tab({})], status: 409 });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, 'tabs.remove 7']);
});

test('an answer that is not the dashboard’s, or names no web address, changes nothing', async () => {
  for (const [status, answer] of /** @type {[number, object][]} */ ([
    [404, { error: 'Not found.' }],
    [200, { app: 'something-else', url: 'https://github.com/acme' }],
    [200, { app: 'accounts-dash' }],
    [200, { app: 'accounts-dash', url: 'javascript:alert(1)' }],
    [200, { app: 'accounts-dash', url: 'file:///etc/passwd' }],
    [200, { app: 'accounts-dash', url: 'https://github.com/acme', start: 'javascript:alert(1)' }],
  ])) {
    const { calls, handle } = helper({ tabs: [tab({})], status, answer });
    await handle({ tabId: 7, frameId: 0, url: GO });
    assert.deepEqual(calls, [ASKED], JSON.stringify(answer));
  }
});

test('a failure is noted and does not escape', async () => {
  const { calls, registered } = helper({ answer: { app: 'accounts-dash', url: 'not an address' } });
  registered.listener?.({ tabId: 7, frameId: 0, url: GO });
  await new Promise((resolve) => { setTimeout(resolve, 10); });
  assert.equal(calls.length, 2);
  assert.match(calls[1], /^warn Accounts tab helper: TypeError/);
});

// ── Switching to an account on the site's own page ──────────────────────

const INSTAGRAM = { app: 'accounts-dash', url: 'https://www.instagram.com/', start: 'https://www.instagram.com/', strict: true, switch_to: ' @Second.Account ' };
const ALLOWED = 'permissions.contains {"origins":["https://www.instagram.com/*"]}';
const SHOWN = ['tabs.update 3 {"active":true}', 'windows.update 30 {"focused":true}', 'tabs.remove 7'];
const start = tab({ id: 3, windowId: 30, url: 'https://www.instagram.com/' });
const steps = (/** @type {number} */ id, /** @type {number} */ wait, act = true) => `page ${id} switchInstagram ["second.account",${wait},${act}]`;

test('in a tab on the site’s start page, the account is picked there and the outcome goes to the dashboard', async () => {
  const { calls, handle } = helper({ tabs: [start], answer: INSTAGRAM, page: ['already'] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, ALLOWED, ...SHOWN, steps(3, 3000), 'badge “”', said('already')]);
});

test('a tab that Chrome put to sleep, or that is still loading, gets as long as a new one', async () => {
  for (const state of [{ discarded: true }, { status: 'loading' }]) {
    const { calls, handle } = helper({ tabs: [{ ...start, ...state }], answer: INSTAGRAM, page: ['already'] });
    await handle({ tabId: 7, frameId: 0, url: GO });
    assert.equal(calls[5], steps(3, 10000), JSON.stringify(state));
  }
});

test('after picking the account, the helper looks until the page shows it', async () => {
  const loading = new Error('Frame with ID 0 was removed.');
  const { calls, handle } = helper({ tabs: [start], answer: INSTAGRAM, page: ['chosen', loading, 'no-control', 'already'] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls.slice(5), [steps(3, 3000), steps(3, 0, false), steps(3, 0, false), steps(3, 0, false), 'badge “”', said('switched')]);
});

test('a page that never shows the picked account is reported as such', async () => {
  const { calls, handle } = helper({ tabs: [start], answer: INSTAGRAM, page: ['chosen', 'other', 'other', 'other', 'other', 'other', 'other', 'already'] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.equal(calls.filter((call) => call === steps(3, 0, false)).length, 6);
  assert.equal(calls.at(-1), said('unconfirmed'));
});

test('what the page’s steps could not do is passed on as it is', async () => {
  for (const outcome of ['no-control', 'no-list', 'not-listed']) {
    const { calls, handle } = helper({ tabs: [start], answer: INSTAGRAM, page: [outcome] });
    await handle({ tabId: 7, frameId: 0, url: GO });
    assert.deepEqual(calls.slice(5), [steps(3, 3000), 'badge “”', said(outcome)]);
  }
});

test('steps that cannot run in the page count as failed', async () => {
  for (const page of [[new Error('Cannot access contents of the page.')], [undefined]]) {
    const { calls, handle } = helper({ tabs: [start], answer: INSTAGRAM, page: /** @type {(string | Error)[]} */ (page) });
    await handle({ tabId: 7, frameId: 0, url: GO });
    assert.equal(calls.at(-1), said('failed'));
  }
});

test('a tab elsewhere on the site cannot show the list of accounts, so the start page loads in the new tab', async () => {
  const inbox = tab({ id: 3, windowId: 30, url: 'https://www.instagram.com/direct/inbox/' });
  const { calls, handle, watching } = helper({ tabs: [inbox], answer: INSTAGRAM, page: ['chosen', 'already'] });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, ALLOWED, 'tabs.update 7 {"url":"https://www.instagram.com/"}',
    steps(7, 10000), steps(7, 0, false), 'badge “”', said('switched')]);
  assert.equal(watching.size, 0, 'it stopped watching the tab load');
});

test('a new tab that does not load the site is reported, and nothing runs in it', async () => {
  const { calls, handle, watching } = helper({ answer: INSTAGRAM, loads: false });
  await handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(calls, [ASKED, ALLOWED, 'tabs.update 7 {"url":"https://www.instagram.com/"}', 'badge “”', said('not-loaded')]);
  assert.equal(watching.size, 0);
});

test('where the helper was not allowed on the site, it only opens the account and marks its icon', async () => {
  const open = helper({ tabs: [start], answer: INSTAGRAM, allowed: false });
  await open.handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(open.calls, [ASKED, ALLOWED, ...SHOWN, 'badge “!”', said('not-allowed')]);
  const fresh = helper({ answer: INSTAGRAM, allowed: false });
  await fresh.handle({ tabId: 7, frameId: 0, url: GO });
  assert.deepEqual(fresh.calls, [ASKED, ALLOWED, 'tabs.update 7 {"url":"https://www.instagram.com/"}', 'badge “!”', said('not-allowed')]);
});

test('an account with nothing to switch to, or on a site the helper has no steps for, opens as before', async () => {
  for (const answer of [
    { ...INSTAGRAM, switch_to: '' },
    { ...INSTAGRAM, switch_to: 7 },
    { app: 'accounts-dash', url: 'https://github.com/acme', strict: false, switch_to: 'acme' },
    { app: 'accounts-dash', url: 'https://constructor/', strict: false, switch_to: 'acme' },   // not a site just because objects have such a key
  ]) {
    const { calls, handle } = helper({ tabs: [tab({ id: 3, windowId: 30, url: answer.url })], answer });
    await handle({ tabId: 7, frameId: 0, url: GO });
    assert.deepEqual(calls, [ASKED, ...SHOWN], JSON.stringify(answer));
  }
});

test('a click on the helper’s icon asks to allow it on the sites it can switch accounts on', async () => {
  const { calls, registered } = helper();
  registered.clicked?.();
  await new Promise((resolve) => { setTimeout(resolve, 10); });
  assert.deepEqual(calls, ['permissions.request {"origins":["https://www.instagram.com/*"]}', 'badge “”']);
  const refused = helper({ allowed: false });
  refused.registered.clicked?.();
  await new Promise((resolve) => { setTimeout(resolve, 10); });
  assert.deepEqual(refused.calls, ['permissions.request {"origins":["https://www.instagram.com/*"]}']);
});

// The steps for Instagram, on a stand-in for its page: boxes with text, of which some are shown.

class Box {
  /**
   * @param {string} text  the box's own text
   * @param {Box[]} [kids]
   * @param {{ role?: string, hidden?: boolean, onclick?: () => void }} [more]
   */
  constructor(text, kids = [], { role = '', hidden = false, onclick } = {}) {
    Object.assign(this, { text, role, hidden, onclick });
    /** @type {Box[]} */
    this.children = [];
    /** @type {Box | null} */
    this.parentElement = null;
    for (const kid of kids) this.append(kid);
  }
  /** @param {Box} kid */
  append(kid) { kid.parentElement = this; this.children.push(kid); }
  /** @returns {string} */
  get textContent() { return this.text + this.children.map((kid) => kid.textContent).join(''); }
  /** @returns {Box[]} */
  all() { return this.children.flatMap((kid) => [kid, ...kid.all()]); }
  /** @param {string} selector */
  querySelectorAll(selector) { return selector === '*' ? this.all() : this.all().filter((box) => box.role === 'dialog'); }
  /** @returns {boolean} */
  shown() { return !this.hidden && (!this.parentElement || this.parentElement.shown()); }
  getClientRects() { return this.shown() ? [{}] : []; }
  click() { for (let at = /** @type {Box | null} */ (this); at; at = at.parentElement) at.onclick?.(); }
}

/**
 * Instagram's start page, as far as the steps look at it.
 * @param {object} [options]
 * @param {string} [options.inUse]      the account the page is on
 * @param {string[] | null} [options.listed]  what the list of accounts holds; null: it does not open
 * @param {boolean} [options.narrow]    the window is too narrow for the column with the control
 */
function instagram({ inUse = 'first.account', listed = ['first.account', 'second.account'], narrow = false } = {}) {
  /** @type {string[]} */
  const clicked = [];
  const page = new Box('');
  const control = new Box('', [new Box('Switch')], {
    onclick: () => {
      clicked.push('Switch');
      if (listed) {
        page.append(new Box('', [new Box('Switch accounts'),
          ...listed.map((name) => new Box('', [new Box(''), new Box(name)], { onclick: () => clicked.push(name) })),
          new Box('Log into an Existing Account')], { role: 'dialog' }));
      }
    },
  });
  page.append(new Box('', [new Box('Home'), new Box('Profile'), new Box('Switch appearance')]));
  page.append(new Box('', [
    new Box('', [new Box(''), new Box('', [new Box('', [new Box(inUse)]), new Box('The First')]), control]),
    new Box('', [new Box('Suggested for you'), new Box('', [new Box('second.account'), new Box('Follow')])]),
  ], { hidden: narrow }));
  return { page, clicked };
}

/** @param {{ page: Box, clicked: string[] }} site  @param {boolean} [act] */
async function onPage(site, act = true) {
  const { context, switchInstagram } = helper();
  context.document = site.page;
  return [await switchInstagram('second.account', 4000, act), site.clicked];
}

test('on Instagram, the account is picked in the list that “Switch” opens', async () => {
  assert.deepEqual(await onPage(instagram()), ['chosen', ['Switch', 'second.account']]);
});

test('on Instagram, nothing is clicked when the account is the one in use, or when only asked which is', async () => {
  assert.deepEqual(await onPage(instagram({ inUse: 'second.account' })), ['already', []]);
  assert.deepEqual(await onPage(instagram({ inUse: 'second.account' }), false), ['already', []]);
  assert.deepEqual(await onPage(instagram(), false), ['other', []]);
});

test('on Instagram, an account named elsewhere on the page is not taken for the one in use, and is not clicked there', async () => {
  // “second.account” is among the suggestions, beside the row with the control.
  assert.deepEqual(await onPage(instagram({ listed: ['first.account'] })), ['not-listed', ['Switch']]);
});

test('on Instagram, a page without the control or without the list is told apart', async () => {
  assert.deepEqual(await onPage(instagram({ narrow: true })), ['no-control', []]);
  assert.deepEqual(await onPage(instagram({ listed: null })), ['no-list', ['Switch']]);
});

test('on Instagram, the control is waited for while the page is still filling in', async () => {
  const site = instagram({ narrow: true });
  let looks = 0;
  const all = site.page.all.bind(site.page);
  site.page.all = () => { looks += 1; if (looks === 5) site.page.children[1].hidden = false; return all(); };
  assert.deepEqual(await onPage(site), ['chosen', ['Switch', 'second.account']]);
});
