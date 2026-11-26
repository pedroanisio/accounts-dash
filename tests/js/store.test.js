// @ts-check
// What web/js/store.js answers about the data. The module reads its saved preferences when
// it is loaded, so each test that cares gives it a browser store of its own first.
import assert from 'node:assert/strict';
import { test } from 'node:test';

/** @typedef {typeof import('../../web/js/store.js')} Store */

let loads = 0;

/**
 * Load a fresh copy of the store, as a page that starts with these saved preferences.
 * @param {Record<string, string>} [saved]
 * @returns {Promise<Store & { saved: Map<string, string> }>}
 */
async function load(saved = {}) {
  const kept = new Map(Object.entries(saved));
  Object.assign(globalThis, {
    localStorage: {
      getItem: (/** @type {string} */ key) => kept.get(key) ?? null,
      setItem: (/** @type {string} */ key, /** @type {string} */ value) => { kept.set(key, value); },
    },
  });
  loads += 1;
  const store = await import(`../../web/js/store.js?copy=${loads}`);
  return { ...store, saved: kept };
}

const profile = (/** @type {object} */ fields) => (
  { dir: 'Default', name: 'Ana', email: 'ana@example.com', domain: '', managed: false, helper: null, nick: '', ...fields });
const account = (/** @type {object} */ fields) => ({
  id: 'a1', service: 'GitHub', label: '', project: '', env: '', profile: 'Default', url: 'https://github.com/',
  login: '', notes: '', groups: [], tags: [], last_opened: 0, ...fields,
});

/** A store with two identities, three services, two groups and four accounts. */
async function filled() {
  const store = await load();
  Object.assign(store.state, {
    profiles: [profile({}), profile({ dir: 'Profile 1', name: 'Work', email: 'ana@acme.test', domain: 'acme.test', nick: 'acme' })],
    groups: [{ id: 'g1', name: 'Daily' }, { id: 'g2', name: 'On call' }],
    services: [{ name: 'GitHub', url: 'https://github.com/' }, { name: 'Grafana', url: 'https://grafana.acme.test/', id: 's1' },
      { name: 'Sentry', url: 'https://sentry.io/' }],
    accounts: [
      account({ id: 'a1', project: 'web', groups: ['g1'], tags: ['code'] }),
      account({ id: 'a2', service: 'github', label: 'work', profile: 'Profile 1', project: 'api', env: 'production', notes: 'deploy keys' }),
      account({ id: 'a3', service: 'Wiki', url: 'https://wiki.acme.test/', profile: 'Profile 1', groups: ['g1', 'gone'], login: 'ana.w' }),
      account({ id: 'a4', service: 'Jira', profile: 'Profile 9', tags: ['code', 'tickets'] }),
    ],
  });
  return store;
}

test('a page that was never used starts on “All accounts” with nothing folded', async () => {
  const { view, folded, foldedLanes, collapsed } = await load();
  assert.deepEqual(view, { nav: { kind: 'all', key: '' }, query: '', selected: 0, navigated: false, drag: null });
  assert.deepEqual([folded.size, foldedLanes.size, collapsed.size], [0, 0, 0]);
});

test('the page and the folded lists are remembered', async () => {
  const store = await load({ nav: '{"kind":"group","key":"g2"}', navFolded: '["tags"]', lanesFolded: '["g1","none"]' });
  assert.deepEqual(store.view.nav, { kind: 'group', key: 'g2' });
  assert.deepEqual([[...store.folded], [...store.foldedLanes]], [['tags'], ['g1', 'none']]);

  store.view.nav = { kind: 'tag', key: 'code' };
  store.saveNav();
  store.folded.add('groups');
  store.saveSet('navFolded', store.folded);
  assert.equal(store.saved.get('nav'), '{"kind":"tag","key":"code"}');
  assert.equal(store.saved.get('navFolded'), '["tags","groups"]');
});

test('a saved preference that makes no sense is ignored', async () => {
  for (const nav of ['not json', '7', 'null', '[]', '{"kind":3}', '{"key":"x"}']) {
    const { view, folded } = await load({ nav, navFolded: '{"a":1}' });
    assert.deepEqual(view.nav, { kind: 'all', key: '' }, nav);
    assert.equal(folded.size, 0);
  }
  assert.deepEqual((await load({ nav: '{"kind":"tag"}' })).view.nav, { kind: 'tag', key: '' });
  assert.deepEqual((await load({ navFolded: '[1,"a"]' })).folded, new Set(['1', 'a']));
});

test('a browser that refuses to store anything does not stop the page', async () => {
  Object.assign(globalThis, {
    localStorage: {
      getItem() { throw new Error('blocked'); },
      setItem() { throw new Error('blocked'); },
    },
  });
  const store = await import('../../web/js/store.js?copy=blocked');
  assert.deepEqual(store.view.nav, { kind: 'all', key: '' });
  store.saveNav();
  store.saveSet('navFolded', store.folded);
});

test('redraw calls the function the page named', async () => {
  const store = await load();
  let drawn = 0;
  store.redraw();                 // before the page named one: nothing happens
  store.setRenderer(() => { drawn += 1; });
  store.redraw();
  assert.equal(drawn, 1);
});

test('profiles, groups and services are found by what accounts name them by', async () => {
  const store = await filled();
  assert.equal(store.profileOf('Profile 1')?.nick, 'acme');
  assert.equal(store.profileOf('Profile 9'), undefined);
  assert.equal(store.groupOf('g2')?.name, 'On call');
  assert.equal(store.groupOf('gone'), undefined);
  assert.equal(store.groupOf(null), undefined);
  assert.equal(store.serviceOf('github')?.name, 'GitHub');
  assert.equal(store.serviceOf('GitHub'), undefined, 'the key is the name in lower case');
  assert.equal(store.serviceUrl('grafana'), 'https://grafana.acme.test/');
  assert.equal(store.serviceUrl('wiki'), 'https://wiki.acme.test/', 'an unlisted service has the address of its first account');
  assert.equal(store.serviceUrl('nope'), '');
});

test('an identity goes by its short name, else its email, and a missing one is said to be missing', async () => {
  const store = await filled();
  assert.equal(store.identityText('Default'), 'ana@example.com');
  assert.equal(store.identityText('Profile 1'), 'acme');
  assert.equal(store.identityText('Profile 9'), 'missing profile “Profile 9”');
  assert.equal(store.identityLong('Default'), 'ana@example.com');
  assert.equal(store.identityLong('Profile 1'), 'acme — ana@acme.test');
  assert.equal(store.identityLong('Profile 9'), 'missing profile “Profile 9”');
  store.state.profiles[0].email = '';
  assert.equal(store.identityText('Default'), 'Ana');
});

test('each identity keeps its colour, and a missing one is grey', async () => {
  const store = await filled();
  assert.notEqual(store.colorOf('Default'), store.colorOf('Profile 1'));
  assert.equal(store.colorOf('Profile 9'), '#9ca3af');
  store.state.profiles = Array.from({ length: 9 }, (_, i) => profile({ dir: `P${i}` }));
  assert.equal(store.colorOf('P8'), store.colorOf('P0'), 'the colours start again after the eighth');
});

test('the sidebar lists services in use and the ones you added, and identities that only accounts name', async () => {
  const store = await filled();
  assert.deepEqual(store.serviceEntries(), [
    { key: 'github', name: 'GitHub' }, { key: 'grafana', name: 'Grafana' }, { key: 'jira', name: 'Jira' }, { key: 'wiki', name: 'Wiki' },
  ]);
  assert.deepEqual(store.identityDirs(), ['Default', 'Profile 1', 'Profile 9']);
  assert.equal(store.hasProjects(), true);
  assert.deepEqual([...store.countBy((a) => a.profile)], [['Default', 1], ['Profile 1', 2], ['Profile 9', 1]]);
});

test('the search looks at everything known about an account', async () => {
  const store = await filled();
  /** @param {string} query */
  const found = (query) => {
    store.view.query = query;
    return store.state.accounts.filter(store.matches).map((a) => a.id);
  };
  assert.deepEqual(found('github'), ['a1', 'a2']);
  assert.deepEqual(found('acme'), ['a2', 'a3'], 'an identity’s short name and email');
  assert.deepEqual(found('daily'), ['a1', 'a3'], 'a group’s name');
  assert.deepEqual(found('tickets'), ['a4'], 'a tag');
  assert.deepEqual(found('deploy'), ['a2'], 'the notes');
  assert.deepEqual(found('ana.w'), ['a3'], 'the sign-in name');
  assert.deepEqual(found('prod api'), ['a2'], 'every word must be there');
  assert.deepEqual(found('github.com'), [], 'the address is not searched');
});

test('each kind of page has its accounts', async () => {
  const store = await filled();
  /**
   * @param {string} kind
   * @param {string} key
   */
  const page = (kind, key) => {
    store.view.nav = { kind, key };
    return store.pageAccounts().map((a) => a.id);
  };
  assert.deepEqual(page('all', ''), ['a1', 'a2', 'a3', 'a4']);
  assert.deepEqual(page('project', 'web'), ['a1']);
  assert.deepEqual(page('project', ''), ['a3', 'a4']);
  assert.deepEqual(page('group', 'g1'), ['a1', 'a3']);
  assert.deepEqual(page('identity', 'Profile 1'), ['a2', 'a3']);
  assert.deepEqual(page('tag', 'code'), ['a1', 'a4']);
  assert.deepEqual(page('service', 'github'), ['a1', 'a2'], 'both spellings of the service');
});

test('a page that no longer exists is not valid', async () => {
  const store = await filled();
  /**
   * @param {string} kind
   * @param {string} key
   */
  const valid = (kind, key) => {
    store.view.nav = { kind, key };
    return store.navIsValid();
  };
  assert.deepEqual([valid('all', ''), valid('project', 'web'), valid('project', ''), valid('group', 'g2'),
    valid('identity', 'Profile 9'), valid('tag', 'code'), valid('service', 'grafana')], Array(7).fill(true));
  assert.deepEqual([valid('project', 'old'), valid('group', 'gone'), valid('identity', 'Profile 2'), valid('tag', 'old'),
    valid('service', 'sentry'), valid('settings', '')], Array(6).fill(false));
  for (const acc of store.state.accounts) acc.project = '';
  assert.equal(valid('project', ''), false, 'with no project anywhere there is no project page');
});
