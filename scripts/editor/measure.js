// Measuring with a meter, a bench supply or an oscilloscope: what can be measured, how, and what the value says.
// Plain functions, as in model.js. tests/editor-measure.test.mjs checks them. The columns are those of measure.py.

/** power: is the board switched on for it. near: how far from what is expected still counts as right (share, at least). */
export const WHAT = {
  ohm: { title: 'Resistance', unit: '\u03a9', power: false, near: [0.1, 0.2], set: 'Set the meter to \u03a9.', wait: 'Wait until the number stands still. Parts beside the path count too, so it can read lower than you expect.' },
  diode: { title: 'Diode test', unit: 'V', power: false, near: [0.1, 0.05], set: 'Set the meter to the diode sign.', wait: 'A silicon diode shows about 0.6 V one way and OL the other way.' },
  dc: { title: 'DC volts', unit: 'V', power: true, near: [0.05, 0.05], set: 'Set the meter to V with the straight line (DC).', wait: 'Touch only the two points: a slip can short them.' },
  ac: { title: 'AC volts', unit: 'V', power: true, near: [0.1, 0.05], set: 'Set the meter to V with the wave (AC).', wait: 'Touch only the two points: a slip can short them.' },
  amp: { title: 'Current', unit: 'A', power: true, near: [0.2, 0.005], set: 'Bench supply off. Set the voltage of the board, and a current limit just above what it should take.', wait: 'Switch it on and read the amps on the supply. Without one: put the meter in line with the plus wire, never across the supply.' },
  hz: { title: 'Frequency', unit: 'Hz', power: true, near: [0.01, 1], set: 'Set the meter to Hz, or use the oscilloscope.', wait: 'The probe can stop a crystal: measure at the clock output if there is one.' },
  wave: { title: 'Oscilloscope', unit: 'Vpp', power: true, near: [0.1, 0.1], set: 'Use an oscilloscope that is a good deal faster than the signal.', wait: 'Write down the volts from the lowest to the highest point, and in the note what you see or the name of the picture you saved.' },
};

const PREFIX = { G: 1e9, M: 1e6, k: 1e3, K: 1e3, '': 1, m: 1e-3, '\u00b5': 1e-6, '\u03bc': 1e-6, u: 1e-6, n: 1e-9 };
const tidy = (n) => String(+n.toPrecision(12));

/** What somebody typed, in volts, ohms, amps or hertz: "4k7" is 4700, "120 mA" is 0.12. null when it says nothing. */
export function readValue(typed) {
  const t = typed.trim().replace(/(\d),(\d)/, '$1.$2');
  if (/^([o0]\.?l\.?|open|inf(inity)?|\u221e)$/i.test(t)) return 'OL';
  const inside = /^([+-]?\d+)([kKMRrVv])(\d+)$/.exec(t);              // the letter stands for the point
  if (inside) return tidy(+`${inside[1]}.${inside[3]}` * (/[RrVv]/.test(inside[2]) ? 1 : PREFIX[inside[2]]));
  const m = /^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)\s*([GMkKmu\u00b5\u03bcn]?)\s*(?:vpp|v|volts?|\u03a9|\u2126|ohms?|r|a|amps?|hz)?$/i.exec(t);
  return m && m[2] in PREFIX ? tidy(+m[1] * PREFIX[m[2]]) : null;
}

/** A number, ">5" or "<1"; '' when nothing is expected, null when it cannot be read. */
export function readExpected(typed) {
  const [, sign, rest] = /^\s*([<>]?)(.*)$/.exec(typed);
  if (!sign && !rest.trim()) return '';
  const v = readValue(rest);
  return v === null || v === 'OL' ? null : sign + v;
}

export function show(value, what) {
  if (value === '' || value === 'OL') return value;
  const n = +value;
  const size = Math.abs(n);
  const p = size === 0 || size >= 1 && size < 1e3 || what === 'ohm' && size < 1 ? '' : size >= 1e6 ? 'M' : size >= 1e3 ? 'k' : size >= 1e-3 ? 'm' : '\u00b5';
  return `${+(n / PREFIX[p]).toPrecision(4)} ${p}${WHAT[what].unit}`;
}
export const showExpected = (r) => (/^[<>]/.test(r.expected) ? `${r.expected[0] === '>' ? 'more than' : 'less than'} ${show(r.expected.slice(1), r.what)}` : show(r.expected, r.what));

/** good, off, or nothing when there is no value or nothing was expected. */
export function verdict({ what, value, expected }) {
  if (value === '' || expected === '') return '';
  const v = value === 'OL' ? Infinity : +value;
  if (expected[0] === '>') return v > +expected.slice(1) ? 'good' : 'off';
  if (expected[0] === '<') return v < +expected.slice(1) ? 'good' : 'off';
  const [share, least] = WHAT[what].near;
  return Math.abs(v - expected) <= Math.max(least, share * Math.abs(expected)) + 1e-9 ? 'good' : 'off';
}

/** What to do for one measurement, step by step. nice: gives a point its full name. */
export function howTo(r, nice = (label) => label) {
  const w = WHAT[r.what];
  const leads = r.ref_label ? `Black lead on ${nice(r.ref_label)}. Red lead on ${nice(r.label)}.` : `Measure at ${nice(r.label)}.`;
  if (r.what === 'amp') return [w.set, `Plus of the supply to ${nice(r.label)}${r.ref_label ? `, minus to ${nice(r.ref_label)}` : ''}.`, w.wait];
  return [w.power ? 'Power on.' : 'Power off, and the battery out. Give the capacitors a minute to empty.', w.set,
    r.what === 'wave' ? `Ground clip on ${r.ref_label ? nice(r.ref_label) : 'ground'}, and on nothing else. Tip on ${nice(r.label)}.`
      : leads,
    w.wait];
}

// ------------------------------------------------------------------ the list

const three = (v) => (v === '' || v == null ? '' : (+v).toFixed(3));
const same = (a, b) => a.what === b.what && a.label === b.label && a.ref_label === b.ref_label;
const number = (r) => parseInt(String(r.id).replace(/\D/g, ''), 10) || 0;

function append(list, rows) {
  let n = Math.max(0, ...list.map(number));
  return [...list, ...rows.map((r) => ({ id: `V${(n += 1)}`, what: r.what, side: r.side, x_mm: three(r.x_mm), y_mm: three(r.y_mm), label: r.label, ref_side: r.ref_side || '',
    ref_x_mm: three(r.ref_x_mm), ref_y_mm: three(r.ref_y_mm), ref_label: r.ref_label || '', expected: r.expected || '', value: r.value || '', note: r.note || '', time: r.time || '' }))];
}

/** The list with the places of a plan added that are not in it yet. */
export function withPlan(list, plan) {
  const fresh = plan.filter((p) => !list.some((r) => same(r, p)));
  return fresh.length ? append(list, fresh) : list;
}
export const addPoint = (list, { what, end, black, value, expected, note, time }) => append(list, [{ what, side: end.side, x_mm: end.x, y_mm: end.y, label: end.label,
  ref_side: black?.side, ref_x_mm: black?.x, ref_y_mm: black?.y, ref_label: black?.label, value, expected, note, time }]);
export const fillIn = (list, id, change) => list.map((r) => (r.id === id ? { ...r, ...change } : r));

const todo = (r) => r.value === '';
export const next = (list, skipped) => list.find((r) => todo(r) && !skipped.has(r.id)) || list.find(todo);

/** Supplies that read almost nothing to ground with the power off. */
export const shorts = (list) => list.filter((r) => r.what === 'ohm' && r.expected[0] === '>' && verdict(r) === 'off');
