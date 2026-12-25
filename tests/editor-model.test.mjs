// The page's logic, without a page. Run with:  node --test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as M from '../scripts/editor/model.js';

const auto = [
  { id: 'tv1', side: 'top', kind: 'via', x: 4, y: 4, w: 0.62, h: 0.62 },
  { id: 'tc1', side: 'top', kind: 'part', x: 9, y: 7, w: 1.6, h: 0.8 },
  { id: 'bv1', side: 'bottom', kind: 'via', x: 4.1, y: 4, w: 0.62, h: 0.62 },
];
const pins = [
  { ref: 'U1', pad: '1', side: 'top', x: 12, y: 5, w: 0.6, h: 1.5, net: 'VCC', name: 'VDD' },
  { ref: 'U1', pad: '10', side: 'top', x: 14, y: 5, w: 0.6, h: 1.5, net: '', name: '' },
  { ref: 'J1', pad: '1', side: 'both', x: 2, y: 9, w: 1.7, h: 1.7, net: '', name: '' },
];
const byId = (list) => Object.fromEntries(list.map((i) => [i.id, i]));

test('corrections change the list and can be taken back', () => {
  let r = M.add([], auto, { side: 'top', kind: 'via', x: 5, y: 6, w: 0.6, h: 0.6 });
  assert.equal(r[0].id, 'ta1');
  assert.equal(r[0].x_mm, '5.00');
  r = M.remove(r, byId(M.items(auto, r)).tc1);
  assert.equal(byId(M.items(auto, r)).tc1.removed, true);
  r = M.restore(r, byId(M.items(auto, r)).tc1);
  assert.equal(byId(M.items(auto, r)).tc1.removed, false);
  r = M.change(r, byId(M.items(auto, r)).tv1, 'testpad');
  const now = byId(M.items(auto, r)).tv1;
  assert.deepEqual([now.kind, now.w, now.changed], ['testpad', 0.8, true]);
  r = M.change(r, now, 'via');
  assert.equal(r.filter((q) => q.id === 'tv1').length, 1, 'one row for each item');
  r = M.remove(r, byId(M.items(auto, r)).ta1);
  assert.equal(byId(M.items(auto, r)).ta1, undefined, 'an added item leaves no trace');
});

test('an item is called by its name: given by hand, from the lists, or its number', () => {
  const names = { tc1: 'X1', ta1: 'TP4' };
  let r = [];
  const tc1 = () => byId(M.items(auto, r, names)).tc1;
  assert.equal(tc1().label, 'X1');
  r = M.rename(r, tc1(), ' R12 ');
  assert.deepEqual([tc1().label, tc1().given], ['R12', 'R12']);
  r = M.rename(r, tc1(), 'R13');
  assert.equal(r.length, 1, 'one name for each item');
  assert.equal(byId(M.items(auto, r, names)).tv1.label, 'tv1');
  assert.equal(M.rename(r, tc1(), '').length, 0, 'an empty name gives the number back');
  assert.equal(M.items(auto, M.remove(r, tc1()), names).find((i) => i.id === 'tc1').label, 'X1', 'a removed item gives its name free');
});

test('a name that cannot be used is refused with the reason', () => {
  const list = M.items(auto, M.rename([], byId(M.items(auto, [])).tc1, 'R12'));
  const no = (name, item) => M.badName(name, item, list, pins);
  assert.match(no('R 12', list[0]), /letters/);
  assert.match(no('r12', list[0]), /already/);
  assert.match(no('U1', list[0]), /already/);
  assert.equal(no('R12', byId(list).tc1), '');
  assert.equal(no('', list[0]), '');
});

test('an added item keeps its number when an earlier one goes', () => {
  const at = (x) => ({ side: 'top', kind: 'via', x, y: 1, w: 0.6, h: 0.6 });
  let r = M.add(M.add(M.add([], auto, at(1)), auto, at(2)), auto, at(3));
  assert.deepEqual(r.map((q) => q.id), ['ta1', 'ta2', 'ta3']);
  r = M.remove(r, byId(M.items(auto, r)).ta1);
  assert.deepEqual(M.items(auto, r).filter((i) => i.by === 'hand').map((i) => [i.id, i.x]), [['ta2', 2], ['ta3', 3]]);
  assert.equal(M.add(r, auto, at(4)).at(-1).id, 'ta4', 'a number is not given out twice while others are in use');
});

test('rows from older files get the numbers find_features.py gives them', () => {
  const row = (side, id = '') => ({ action: 'add', side, kind: 'via', id, x_mm: '1', y_mm: '1', w_mm: '', h_mm: '', note: '' });
  assert.deepEqual(M.withIds([row('top'), row('bottom'), row('top')], auto).map((r) => r.id), ['ta1', 'ba2', 'ta3']);
  assert.deepEqual(M.withIds([row('top', 'ta2'), row('top'), row('top', 'ta1')], auto).map((r) => r.id), ['ta2', 'ta3', 'ta1']);
  const remark = { action: '# checked', side: '', kind: '', id: '', x_mm: '', y_mm: '', w_mm: '', h_mm: '', note: '' };
  assert.deepEqual(M.withIds([remark, row('top')], auto).map((r) => r.id), ['', 'ta1']);
});

test('undo and redo cover corrections and readings in one line', () => {
  const h = new M.History();
  h.push({ what: 'review', before: 'a', after: 'b', label: 'one' });
  h.push({ what: 'probes', before: 'x', after: 'y', label: 'two' });
  assert.equal(h.undo().label, 'two');
  assert.equal(h.undo().label, 'one');
  assert.equal(h.undo(), null);
  assert.equal(h.redo().label, 'one');
  h.push({ what: 'review', before: 'b', after: 'c', label: 'three' });
  assert.equal(h.redo(), null, 'a new change ends the redo line');
  h.forget('review');
  assert.equal(h.undo(), null);
});

test('a click finds the nearest item, and a small one before the part it lies on', () => {
  const list = [...M.items(auto, []), { id: 'x', side: 'top', kind: 'via', x: 9.3, y: 7, w: 0.6, h: 0.6 }];
  assert.equal(M.hit(list, 'top', 9.35, 7, 0.25).id, 'x');
  assert.equal(M.hit(list, 'top', 8.4, 7, 0.25).id, 'tc1');
  assert.equal(M.hit(list, 'bottom', 9.3, 7, 0.25), null);
});

test('a reading starts at a pin, an item, or a plain spot', () => {
  const ends = (side, x, y) => M.endpoint({ side, x, y, pins, items: M.items(auto, []), slack: 0.25 }).label;
  assert.equal(ends('top', 12.1, 5.2), 'U1 pin 1');
  assert.equal(ends('bottom', 2.1, 9.1), 'J1 pin 1', 'a pin that goes through is there on both sides');
  assert.equal(ends('top', 4.1, 4), 'via tv1 at 4.0, 4.0');
  assert.equal(ends('top', 9, 7), 'point 9.00, 7.00 (top)', 'the middle of a part is no contact');
  assert.equal(ends('top', 16, 12), 'point 16.00, 12.00 (top)');
});

test('the same two points measured again replace the older reading', () => {
  const a = { side: 'top', x: 1, y: 1, label: 'U1 pin 1' };
  const b = { side: 'bottom', x: 2, y: 2, label: 'J1 pin 1' };
  let p = M.record([], a, b, 'connected', '', '2026-01-02 10:00');
  p = M.record(p, a, { ...b, label: 'J1 pin 2' }, 'open', '4.7', '2026-01-02 10:01');
  p = M.record(p, b, a, 'open', '', '2026-01-02 10:02');
  assert.deepEqual(p.map((q) => [q.id, q.result]), [['M2', 'open'], ['M3', 'open']]);
  assert.equal(p[0].ohms, '4.7');
  assert.equal(p[1].a_x_mm, '2.000');
});

test('going to an item, a pin or a position', () => {
  const s = { items: M.items(auto, [], { tc1: 'X1' }), pins, parts: [{ ref: 'U1', side: 'top', x: 13, y: 6 }], width: 40, height: 30 };
  const first = (q) => M.find(q, s)[0];
  assert.equal(first('tc1').id, 'tc1');
  assert.deepEqual([first('x1').id, first('X1').label], ['tc1', 'X1']);
  assert.deepEqual([first('12.5, 8').x, first('12.5, 8').y], [12.5, 8]);
  assert.deepEqual([first('12.5 8').x, first('c1 r2').x, first('c1 r2').y], [12.5, 15, 25]);
  assert.equal(first('U1').label, 'U1');
  assert.equal(first('U1 pin 10').label, 'U1 pin 10');
  assert.equal(first('u1.10').label, 'U1 pin 10');
  assert.equal(first('vdd').label, 'U1 pin 1', 'by the name in the datasheet');
  assert.equal(first('vcc').label, 'U1 pin 1', 'by its net');
  assert.deepEqual(M.find('99, 99', s), []);
  assert.deepEqual(M.find('  ', s), []);
});

test('the command list is searched by letters in order, whole words first', () => {
  const pick = (q) => M.rank(q, ['Board: Add a Via', 'View: Show the Grid', 'Board: Save'], (t) => t).map((r) => r.item);
  assert.deepEqual(pick('via'), ['Board: Add a Via']);
  assert.equal(pick('sg')[0], 'View: Show the Grid');
  assert.deepEqual(pick('zzz'), []);
  assert.equal(pick('').length, 3);
});

test('the view: fit, zoom round the pointer, and centre', () => {
  const box = { w: 800, h: 600 };
  const v = M.fit(box, { width: 40, height: 30 });
  assert.ok(M.toScreen(v, 0, 0).every((q) => q >= 0) && M.toScreen(v, 40, 30)[0] <= 800);
  const before = M.toBoard(v, 200, 150);
  const z = M.zoom(v, 2, 200, 150);
  M.toBoard(z, 200, 150).forEach((q, i) => assert.ok(Math.abs(q - before[i]) < 1e-9));
  assert.deepEqual(M.toScreen(M.centre(z, box, 10, 10), 10, 10), [400, 300]);
  assert.ok(M.zoom(v, 1e9, 0, 0).s <= 400 && M.zoom(v, 1e-9, 0, 0).s >= 2);
});

test('keys are read the same way on every system', () => {
  const k = (e) => M.keyOf({ ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...e });
  assert.equal(k({ key: 'P', ctrlKey: true, shiftKey: true }), 'Ctrl+Shift+P');
  assert.equal(k({ key: 'k', metaKey: true }), 'Ctrl+K');
  assert.equal(k({ key: 'v' }), 'V');
  assert.equal(k({ key: 'V', shiftKey: true }), 'Shift+V');
  assert.equal(k({ key: ' ' }), 'Space');
  assert.equal(k({ key: '?', shiftKey: true }), '?');
  assert.equal(k({ key: 'Shift', shiftKey: true }), '');
});

test('what the lists themselves show as doubtful', () => {
  const via = (id, side, x) => ({ id, label: id, side, kind: 'via', x, y: 4, w: 0.6, h: 0.6, removed: false });
  const found = (items, known = []) => M.doubtful(items, known, 40, 30).map((p) => p.id);
  assert.deepEqual(found([via('tv1', 'top', 4), via('bv1', 'bottom', 4.3)]), []);
  assert.deepEqual(found([via('tv1', 'top', 4)]), ['tv1'], 'a via goes through: the other side is missing');
  assert.deepEqual(found([via('tv1', 'top', 4)], [{ ref: 'U1', side: 'bottom', x0: 3, y0: 3, x1: 6, y1: 6 }]), [], 'unless a part covers it');
  assert.deepEqual(found([via('tv1', 'top', 4), via('tv2', 'top', 4.2), via('bv1', 'bottom', 4)]), ['tv2'], 'twice the same');
});

test('how many readings the picture agrees with, in words', () => {
  assert.equal(M.agreement({ agree: 0, disagree: 0, unknown: 0 }), '', 'no readings, nothing to say');
  assert.equal(M.agreement({ agree: 5, disagree: 1, unknown: 0 }), 'The picture alone agrees with 5 of 6 readings.');
  assert.equal(M.agreement({ agree: 1, disagree: 0, unknown: 0 }), 'The picture alone agrees with 1 of 1 reading.');
  assert.equal(M.agreement({ agree: 2, disagree: 0, unknown: 3 }), 'The picture alone agrees with 2 of 2 readings. For 3 more it shows no copper at one end.');
});
