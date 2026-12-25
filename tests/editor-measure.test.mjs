// Measuring: reading what somebody typed, judging it, and the list. Run with:  node --test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as Me from '../scripts/editor/measure.js';

const plan = [
  { what: 'ohm', side: 'top', x_mm: 3, y_mm: 3, label: 'TP4', ref_side: 'top', ref_x_mm: 3, ref_y_mm: 8, ref_label: 'TP5', expected: '>5', note: '3V3 to ground' },
  { what: 'dc', side: 'top', x_mm: 3, y_mm: 3, label: 'TP4', ref_side: 'top', ref_x_mm: 3, ref_y_mm: 8, ref_label: 'TP5', expected: '3.3', note: 'The supply 3V3' },
  { what: 'wave', side: 'top', x_mm: 5, y_mm: 3, label: 'TP6', ref_side: 'top', ref_x_mm: 3, ref_y_mm: 8, ref_label: 'TP5', expected: '', note: 'The signal SCL' },
];

test('a value may be typed the way a meter shows it or a person writes it', () => {
  for (const [typed, value] of [['3.3', '3.3'], ['3,3', '3.3'], ['3.30 V', '3.3'], ['3V3', '3.3'], ['4k7', '4700'], ['4.7k', '4700'], ['4.7 k\u03a9', '4700'],
    ['1M', '1000000'], ['120 mA', '0.12'], ['120mV', '0.12'], ['-0.02', '-0.02'], ['32.768 kHz', '32768'], ['47 ohm', '47'], ['10 \u00b5A', '0.00001'], ['0', '0'],
    ['OL', 'OL'], ['o.l', 'OL'], ['0L', 'OL'], ['open', 'OL'], ['1e3', '1000']]) assert.equal(Me.readValue(typed), value, typed);
  for (const typed of ['', 'about 3', '3.3.3', 'V', '5 kg', '--2']) assert.equal(Me.readValue(typed), null, typed);
});

test('a value is shown with its unit, short', () => {
  for (const [value, what, text] of [['3.3', 'dc', '3.3 V'], ['4700', 'ohm', '4.7 k\u03a9'], ['1000000', 'ohm', '1 M\u03a9'], ['0.12', 'amp', '120 mA'], ['0.00001', 'amp', '10 \u00b5A'],
    ['32768', 'hz', '32.77 kHz'], ['0', 'dc', '0 V'], ['-0.02', 'dc', '-20 mV'], ['OL', 'ohm', 'OL'], ['', 'dc', ''], ['1.8', 'wave', '1.8 Vpp'], ['0.4', 'ohm', '0.4 \u03a9']]) {
    assert.equal(Me.show(value, what), text);
  }
});

test('a value is judged only against what was expected', () => {
  const judge = (value, expected, what = 'dc') => Me.verdict({ what, value, expected });
  assert.equal(judge('3.29', '3.3'), 'good');
  assert.equal(judge('2.9', '3.3'), 'off');
  assert.equal(judge('0.02', '0'), 'good');
  assert.equal(judge('3.29', ''), '');
  assert.equal(judge('', '3.3'), '');
  assert.equal(judge('900', '>5', 'ohm'), 'good');
  assert.equal(judge('OL', '>5', 'ohm'), 'good', 'nothing gets through: no short');
  assert.equal(judge('0.4', '>5', 'ohm'), 'off');
  assert.equal(judge('0.4', '<1', 'ohm'), 'good');
  assert.equal(judge('OL', '100', 'ohm'), 'off');
  assert.equal(Me.readExpected('> 5k'), '>5000');
  assert.equal(Me.readExpected('3V3'), '3.3');
  assert.equal(Me.readExpected(''), '');
  assert.equal(Me.readExpected('some'), null);
});

test('the list is made once: what was measured stays, and nothing comes twice', () => {
  let list = Me.withPlan([], plan);
  assert.deepEqual(list.map((r) => [r.id, r.what, r.value, r.x_mm]), [['V1', 'ohm', '', '3.000'], ['V2', 'dc', '', '3.000'], ['V3', 'wave', '', '5.000']]);
  list = Me.fillIn(list, 'V1', { value: '900', time: 'now' });
  assert.equal(Me.withPlan(list, plan), list, 'nothing new: nothing changes');
  const more = Me.withPlan(list, [...plan, { ...plan[1], label: 'U1 pin 8' }]);
  assert.deepEqual(more.map((r) => r.id), ['V1', 'V2', 'V3', 'V4']);
  assert.equal(more[0].value, '900');
});

test('what is next: the first that is still to do, then the ones skipped', () => {
  let list = Me.withPlan([], plan);
  assert.equal(Me.next(list, new Set()).id, 'V1');
  assert.equal(Me.next(list, new Set(['V1'])).id, 'V2');
  assert.equal(Me.next(list, new Set(['V1', 'V2', 'V3'])).id, 'V1');
  for (const r of list) list = Me.fillIn(list, r.id, { value: '1', time: '' });
  assert.equal(Me.next(list, new Set()), undefined);
});

test('no power on after a short, and the power is named when it changes', () => {
  let list = Me.withPlan([], plan);
  assert.equal(Me.WHAT.ohm.power, false);
  assert.equal(Me.WHAT.dc.power, true);
  assert.deepEqual(Me.shorts(list), []);
  list = Me.fillIn(list, 'V1', { value: '0.4', time: '' });
  assert.deepEqual(Me.shorts(list).map((r) => r.id), ['V1']);
  const supply = Me.howTo({ ...plan[0], what: 'amp' });
  assert.ok(supply.findIndex((s) => /current limit/.test(s)) < supply.findIndex((s) => /switch it on/i.test(s)), 'the limit is set before the power is on');
  for (const what of Object.keys(Me.WHAT)) {
    const steps = Me.howTo({ ...plan[0], what });
    assert.ok(steps.length >= 3 && steps.length <= 5, what);
    assert.match(steps[0], Me.WHAT[what].power ? /power on|supply/i : /power off/i, what);
    assert.ok(steps.some((s) => s.includes('TP4')), what);
  }
});

test('a point of your own', () => {
  const end = { side: 'bottom', x: 4, y: 5, label: 'via tv1 at 4.0, 5.0' };
  const list = Me.addPoint([], { what: 'dc', end, black: null, value: '1.2', expected: '', note: 'warm here', time: 'now' });
  assert.deepEqual(list[0], { id: 'V1', what: 'dc', side: 'bottom', x_mm: '4.000', y_mm: '5.000', label: 'via tv1 at 4.0, 5.0', ref_side: '', ref_x_mm: '', ref_y_mm: '',
    ref_label: '', expected: '', value: '1.2', note: 'warm here', time: 'now' });
});
