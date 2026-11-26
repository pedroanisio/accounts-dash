// @ts-check
// The rules in web/js/logic.js, run as they are: the file needs no page.
import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  ago, daysAgo, hostOf, iconKey, iconTone, isProd, matchRank, matchesQuery, parseTags, partition,
  pickIcon, plural, projectNames, sortAccounts, svcKey, tagNames, titleOf,
} from '../../web/js/logic.js';

/**
 * @param {Partial<import('../../web/js/types.js').Account>} fields
 * @returns {import('../../web/js/types.js').Account}
 */
function account(fields) {
  return {
    id: 'a1', service: 'GitHub', label: '', project: '', env: '', profile: 'Default', url: 'https://github.com/',
    login: '', notes: '', groups: [], tags: [], last_opened: 0, ...fields,
  };
}

test('counts are said with the right word', () => {
  assert.equal(plural(1, 'account', 'accounts'), '1 account');
  assert.equal(plural(0, 'account', 'accounts'), '0 accounts');
  assert.equal(plural(2, 'match', 'matches'), '2 matches');
});

test('two spellings of a service share one key', () => {
  assert.equal(svcKey('  GitHub '), 'github');
  assert.equal(svcKey('GITHUB'), svcKey('github'));
});

test('an account is called by its service, and its label when it has one', () => {
  assert.equal(titleOf({ service: 'AWS', label: '' }), 'AWS');
  assert.equal(titleOf({ service: 'AWS', label: 'billing' }), 'AWS · billing');
});

test('an environment is production when its name starts with “prod”', () => {
  assert.deepEqual(['prod', 'production', 'prod-eu'].map(isProd), [true, true, true]);
  assert.deepEqual(['', 'staging', 'preprod', 'Production', undefined].map(isProd), [false, false, false, false, false]);
});

test('the host of an address is in lower case, and nothing for text that is no address', () => {
  assert.equal(hostOf('https://GitLab.com/group/project?x=1'), 'gitlab.com');
  assert.equal(hostOf('http://127.0.0.1:8377/'), '127.0.0.1');
  assert.equal(hostOf('gitlab.com'), '');
  assert.equal(hostOf(''), '');
});

test('a brand colour that would vanish into the page is replaced or adjusted', () => {
  assert.equal(iconTone('000000'), 'ink');
  assert.equal(iconTone('ffffff'), 'ink');
  assert.equal(iconTone('181717'), 'ink');     // GitHub's near-black
  assert.equal(iconTone('1e3a8a'), 'deep');
  assert.equal(iconTone('fde047'), 'pale');
  assert.equal(iconTone('3b82f6'), '');
});

test('an icon comes from the bundled brands first, then from the site, then from the first words', () => {
  const names = { github: 'github', googlecloud: 'googlecloud', aws: 'amazonwebservices' };
  assert.equal(iconKey('Google Cloud'), 'googlecloud');
  assert.deepEqual(pickIcon('Google Cloud', ['example.com'], names, ['example.com']), { slug: 'googlecloud' });
  assert.deepEqual(pickIcon('Intranet', ['', 'wiki.example.com'], names, ['wiki.example.com']), { host: 'wiki.example.com' });
  assert.deepEqual(pickIcon('GitHub Enterprise', ['ghe.example.com'], names, []), { slug: 'github' });
  assert.deepEqual(pickIcon('GitHub Enterprise', ['ghe.example.com'], names, ['ghe.example.com']), { host: 'ghe.example.com' });
  assert.equal(pickIcon('Intranet', [''], names, ['']), null, 'an unknown host has no site icon');
  assert.equal(pickIcon('AW console', [], { aw: 'x' }, []), null, 'two letters are too few to go by');
  assert.equal(pickIcon('', [], names, []), null);
});

test('when an account was opened is said in the largest unit that fits', () => {
  const now = 1_000_000;
  assert.equal(ago(0, now), 'never opened');
  assert.equal(ago(now - 59, now), 'opened just now');
  assert.equal(ago(now + 30, now), 'opened just now', 'a clock that is behind does not give a negative time');
  assert.equal(ago(now - 60, now), 'opened 1 min ago');
  assert.equal(ago(now - 3599, now), 'opened 59 min ago');
  assert.equal(ago(now - 3600, now), 'opened 1 h ago');
  assert.equal(ago(now - 86400, now), 'opened yesterday');
  assert.equal(ago(now - 3 * 86400, now), 'opened 3 days ago');
  assert.equal(daysAgo(0, now), 'unknown');
  assert.equal(daysAgo(now - 100, now), 'today');
  assert.equal(daysAgo(now - 86400, now), 'yesterday');
  assert.equal(daysAgo(now - 90 * 86400, now), '90 days ago');
});

test('a search matches when every word is somewhere in the texts', () => {
  const texts = ['GitHub', 'Billing', undefined, 'acme'];
  assert.equal(matchesQuery('git acme', texts), true);
  assert.equal(matchesQuery('  BILL  ', texts), true);
  assert.equal(matchesQuery('git nope', texts), false);
  assert.equal(matchesQuery('', texts), true);
});

test('accounts are sorted by service, then by label, and the list given is left alone', () => {
  const list = [account({ id: 'c', service: 'GitLab' }), account({ id: 'b', label: 'work' }), account({ id: 'a', label: 'home' })];
  assert.deepEqual(sortAccounts(list).map((a) => a.id), ['a', 'b', 'c']);
  assert.deepEqual(list.map((a) => a.id), ['c', 'b', 'a']);
});

test('projects are listed in alphabetical order with “no project” last, each once', () => {
  const list = ['web', '', 'api', 'web'].map((project) => account({ project }));
  assert.deepEqual(projectNames(list), ['api', 'web', '']);
  assert.deepEqual(projectNames([]), []);
});

test('tags are listed once each, in alphabetical order', () => {
  assert.deepEqual(tagNames([account({ tags: ['ops', 'billing'] }), account({ tags: ['billing'] }), account({})]), ['billing', 'ops']);
});

test('typed tags are tidied: lower case, single spaces, no empty ones, each once', () => {
  assert.deepEqual(parseTags(' Ops, on  call ,,ops, Billing '), ['ops', 'on call', 'billing']);
  assert.deepEqual(parseTags(''), []);
  assert.deepEqual(parseTags(' , '), []);
});

test('lanes are split into columns so that the tallest column is as short as it can be', () => {
  assert.deepEqual(partition([1, 1, 1, 1], 2), [2, 2]);
  assert.deepEqual(partition([5, 1, 1, 1], 2), [1, 3]);
  assert.deepEqual(partition([1, 1, 1, 5], 2), [3, 1]);
  assert.deepEqual(partition([3, 3, 3], 3), [1, 1, 1]);
  assert.deepEqual(partition([2, 7, 1], 1), [3]);
  // every weight is placed, in order, and no run is empty
  const weights = [1.6, 3.6, 0.6, 2.6, 2.6, 1.6, 4.6];
  for (let count = 1; count <= weights.length; count += 1) {
    const sizes = partition(weights, count);
    assert.equal(sizes.length, count);
    assert.equal(sizes.reduce((a, b) => a + b, 0), weights.length);
    assert.ok(sizes.every((size) => size > 0), `${count} columns: ${sizes}`);
  }
});

test('what was typed in a picker is ranked: the same, starts with, a word starts with, inside', () => {
  assert.equal(matchRank('GitHub', 'github'), 0);
  assert.equal(matchRank('GitHub', 'git'), 1);
  assert.equal(matchRank('Google Cloud', 'clo'), 2);
  assert.equal(matchRank('São-Paulo', 'pau'), 2);
  assert.equal(matchRank('GitHub', 'hub'), 3);
  assert.equal(matchRank('GitHub', 'u'), -1, 'one letter inside a word is too little');
  assert.equal(matchRank('GitHub', 'lab'), -1);
});
