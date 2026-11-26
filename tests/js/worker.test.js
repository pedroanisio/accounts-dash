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
 */
function helper({ tabs = [], status = 200, answer = { app: 'accounts-dash', url: 'https://github.com/acme', strict: false } } = {}) {
  /** @type {string[]} */
  const calls = [];
  /** @type {{ listener?: (details: object) => void, filter?: object }} */
  const registered = {};
  const context = vm.createContext({
    URL,
    console: { warn: (/** @type {unknown[]} */ ...args) => calls.push(`warn ${args.join(' ')}`) },
    fetch: async (/** @type {string} */ url, /** @type {{ headers: object, cache: string }} */ options) => {
      calls.push(`fetch ${url} ${JSON.stringify(options)}`);
      return { status, ok: status >= 200 && status < 300, json: async () => answer };
    },
    chrome: {
      tabs: {
        query: async () => tabs,
        update: async (/** @type {number} */ id, /** @type {object} */ change) => { calls.push(`tabs.update ${id} ${JSON.stringify(change)}`); },
        remove: async (/** @type {number} */ id) => { calls.push(`tabs.remove ${id}`); },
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
    },
  });
  vm.runInContext(SOURCE, context, { filename: 'worker.js' });
  return {
    calls, registered,
    /** @type {(tabUrl: string, target: URL, strict: boolean) => number} */
    rank: context.rank,
    /** @type {(details: { tabId: number, frameId: number, url: string }) => Promise<void>} */
    handle: context.handle,
  };
}

const ASKED = 'fetch http://127.0.0.1:8377/api/go/ab12?t=ticket%2F1&v=2 {"headers":{"X-Accounts-Dash-Helper":"1"},"cache":"no-store"}';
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
