// @ts-check
// How the page's modules may depend on each other, checked by reading their source.
// The Python side has the same kind of check in tests/test_layers.py.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';

const WEB = new URL('../../web/', import.meta.url);

// A module may import only modules from the rows above its own. That leaves no room for a
// circle, and it keeps the rules (logic) and the data (store) free of the page.
const TIERS = [
  ['types', 'logic'],
  ['api', 'dom', 'store'],
  ['actions'],
  ['combo', 'drag', 'selection', 'service-icons'],
  ['account-dialog', 'discover-dialog', 'group-dialog', 'identity-dialog', 'import-dialog', 'service-dialog', 'tag-dialog'],
  ['cards', 'sidebar'],
  ['lanes', 'page-head'],
  ['page'],
];
// These reach nothing else at all: the rules, the two doors to the outside, and the types.
const IMPORT_NOTHING = ['types', 'logic', 'api', 'dom'];
// These never touch the page, so Node can run them as they are.
const NO_PAGE = ['types', 'logic', 'api', 'store'];

/**
 * What a module's source imports, as written. Imports of types in comments do not count:
 * nothing is loaded for them.
 * @param {string} source
 */
function imports(source) {
  const code = source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  return [
    ...[...code.matchAll(/^\s*(?:import|export)\s[^'";]*?\sfrom\s*['"]([^'"]+)['"]/gm)].map((m) => m[1]),
    ...[...code.matchAll(/^\s*import\s*['"]([^'"]+)['"]/gm)].map((m) => m[1]),
    ...[...code.matchAll(/\bimport\s*\(\s*['"]?([^'")]*)/g)].map((m) => m[1]),
  ];
}

const names = readdirSync(new URL('js/', WEB)).filter((file) => file.endsWith('.js')).map((file) => file.slice(0, -3)).sort();
const read = (/** @type {string} */ name) => readFileSync(new URL(`js/${name}.js`, WEB), 'utf8');
const tierOf = (/** @type {string} */ name) => TIERS.findIndex((tier) => tier.includes(name));

test('every module has its place in the order, and nothing else is in web/js', () => {
  assert.deepEqual(names, TIERS.flat().sort());
  assert.deepEqual(readdirSync(new URL('js/', WEB)).filter((file) => !file.endsWith('.js')), []);
});

/**
 * Why this module may not import that, or nothing when it may.
 * @param {string} name  the module that imports
 * @param {string} spec  what it imports, as written
 */
function refusal(name, spec) {
  const match = /^\.\/([a-z-]+)\.js$/.exec(spec);
  if (!match) return `${name}.js imports “${spec}”, which is not a module of the page`;
  if (!names.includes(match[1])) return `${name}.js imports ${match[1]}.js, which is not there`;
  return tierOf(match[1]) < tierOf(name) ? '' : `${name}.js may not import ${match[1]}.js`;
}

test('a module imports only modules from the rows above it', () => {
  for (const name of names) {
    for (const spec of imports(read(name))) assert.equal(refusal(name, spec), '');
  }
});

test('the rules and the two doors to the outside import nothing', () => {
  for (const name of IMPORT_NOTHING) assert.deepEqual(imports(read(name)), [], `${name}.js`);
});

test('the rules, the data and the server calls do not touch the page', () => {
  for (const name of NO_PAGE) {
    const code = read(name).replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
    assert.deepEqual(code.match(/\b(document|window)\b/g), null, `${name}.js`);
  }
});

test('the entry imports the modules and nothing else', () => {
  const specs = imports(readFileSync(new URL('app.js', WEB), 'utf8'));
  assert.ok(specs.length > 10);
  for (const spec of specs) {
    const match = /^\.\/js\/([a-z-]+)\.js$/.exec(spec);
    assert.ok(match && names.includes(match[1]), `app.js imports “${spec}”`);
  }
});

test('every file is type-checked', () => {
  for (const [file, source] of [['app.js', readFileSync(new URL('app.js', WEB), 'utf8')],
    ...names.map((name) => [`js/${name}.js`, read(name)])]) {
    assert.ok(source.startsWith('// @ts-check\n'), `web/${file} does not start with // @ts-check`);
  }
});

test('the page loads the icons first, then the entry as a module', () => {
  const html = readFileSync(new URL('index.html', WEB), 'utf8');
  assert.deepEqual(html.match(/<script[^>]*>/g), ['<script src="/icons.js">', '<script type="module" src="/app.js">']);
});

test('every element the code asks for by its id is in index.html', () => {
  const html = readFileSync(new URL('index.html', WEB), 'utf8');
  const inPage = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]));
  const asked = new Map();
  for (const [file, source] of [['app.js', readFileSync(new URL('app.js', WEB), 'utf8')],
    ...names.map((name) => [`js/${name}.js`, read(name)])]) {
    for (const m of source.matchAll(/(?:\$|showError|showFieldIcon)\('([^']+)'/g)) asked.set(m[1], file);
    for (const m of source.matchAll(/'((?:form|dlg|btn)-[a-z-]+)'/g)) asked.set(m[1], file);
  }
  assert.ok(asked.size > 50, `only ${asked.size} ids found: the test no longer reads the code right`);
  for (const [id, file] of asked) assert.ok(inPage.has(id), `web/${file} asks for “${id}”, which index.html does not have`);
});

// The tests above pass on today's code. These show that they would not pass on the wrong code.
test('every way of writing an import is seen', () => {
  const source = [
    "import { a } from './one.js';",
    "import {\n  b,\n  c,\n} from './two.js';",
    "import * as d from \"./three.js\";",
    "import e from './four.js';",
    "import './five.js';",
    "export { f } from './six.js';",
    "const g = await import('./seven.js');",
    "const h = await import(name);",
    "/** @import { T } from './types.js' */",
    "// import { i } from './not-this.js';",
    "const text = 'nothing is imported from here';",
  ].join('\n');
  // An import whose name is worked out when the page runs is given as it is written (“name”),
  // which is no module's name, so the test of the order refuses it.
  assert.deepEqual(imports(source).sort(), ['./five.js', './four.js', './one.js', './seven.js', './six.js', './three.js', './two.js', 'name']);
});

test('an import that breaks the order is refused', () => {
  assert.equal(refusal('cards', './store.js'), '');
  assert.equal(refusal('store', './cards.js'), 'store.js may not import cards.js', 'upwards');
  assert.equal(refusal('cards', './sidebar.js'), 'cards.js may not import sidebar.js', 'sideways');
  assert.equal(refusal('cards', './cards.js'), 'cards.js may not import cards.js', 'itself');
  assert.equal(refusal('cards', './gone.js'), 'cards.js imports gone.js, which is not there');
  for (const spec of ['../app.js', './js/store.js', 'https://example.com/x.js', 'node:fs', 'name']) {
    assert.equal(refusal('cards', spec), `cards.js imports “${spec}”, which is not a module of the page`);
  }
});
