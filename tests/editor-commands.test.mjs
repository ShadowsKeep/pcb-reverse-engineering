// The command list, the menus and the keys fit together. Run with:  node --test
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';

const store = new Map();
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
globalThis.document = { documentElement: { dataset: {} } };
globalThis.fetch = () => new Promise(() => {});

const dir = new URL('../scripts/editor/', import.meta.url);
const { COMMANDS, MENUS, command, press } = await import(new URL('commands.js', dir));
const { PATHS } = await import(new URL('icons.js', dir));
const { S } = await import(new URL('state.js', dir));
const settings = await import(new URL('settings.js', dir));

test('every entry of a menu is a command, and every command has its own id', () => {
  for (const [menu, ids] of MENUS) for (const id of ids) assert.ok(id === '' || command(id), `${menu}: ${id}`);
  assert.equal(new Set(COMMANDS.map((c) => c.id)).size, COMMANDS.length);
});

test('no key stands for two things at the same time', () => {
  const seen = new Map();
  for (const c of COMMANDS) for (const k of c.keys) seen.set(k, [...(seen.get(k) || []), c.id]);
  const twice = [...seen].filter(([, ids]) => ids.length > 1);
  assert.deepEqual(twice, [['N', ['go.next', 'reading.no']]]);
  Object.assign(S, { tab: 'top', second: null });
  assert.deepEqual([command('go.next').when(), command('reading.no').when()], [true, false]);
  S.second = {};
  assert.deepEqual([command('go.next').when(), command('reading.no').when()], [false, true]);
  S.second = null;
});

test('every icon that is asked for is drawn', () => {
  const code = readdirSync(dir).filter((f) => f.endsWith('.js')).map((f) => readFileSync(new URL(f, dir), 'utf8')).join('\n');
  const asked = [...code.matchAll(/(?:\bicon\(|\bicon: |iconButton\()'([a-z]+)'/gi)].map((m) => m[1]);
  assert.ok(asked.length > 40);
  assert.deepEqual([...new Set(asked)].filter((n) => !PATHS[n]), []);
});

test('a letter typed in a field is text, a key with Ctrl is a command', () => {
  const field = { target: { tagName: 'INPUT', type: 'text' } };
  S.tool = 'select';
  assert.equal(press(field, 'V'), false);
  assert.equal(S.tool, 'select');
  assert.equal(press({ target: {} }, 'V'), true);
  assert.equal(S.tool, 'via');
  assert.equal(press(field, 'Ctrl+J'), true);
  assert.equal(press(field, 'Ctrl+C'), false, 'copying stays with the browser');
});

test('keys in two parts', () => {
  assert.equal(press({ target: {} }, 'Ctrl+K'), true);
  assert.match(S.chord, /Waiting/);
  assert.equal(press({ target: {} }, 'Ctrl+S'), true);
  assert.equal(S.tab, 'keys');
  press({ target: {} }, 'Ctrl+K');
  assert.equal(press({ target: {} }, 'V'), true, 'the second key is not taken for a command of its own');
  assert.match(S.chord, /not a command/);
});

test('a setting keeps only what fits it, and only what differs is stored', () => {
  assert.equal(settings.set('add.via', 99), false);
  assert.equal(settings.get('add.via'), 0.6);
  assert.equal(settings.set('add.via', 0.8), true);
  assert.equal(store.get('board-editor.settings'), '{"add.via":0.8}');
  settings.set('add.via', 0.6);
  assert.equal(store.get('board-editor.settings'), '{}');
});
