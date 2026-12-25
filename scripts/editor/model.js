// The editor's logic without a page: the list and its corrections, readings, searching, and the view. All plain
// functions that give back something new, so undo is easy and tests/editor-model.test.mjs can check them.

export const KIND = {
  via: { one: 'via', many: 'Vias', colour: '#00ffff', round: true },
  testpad: { one: 'test pad', many: 'Test pads', colour: '#ff40ff', round: true },
  pad: { one: 'solder pad', many: 'Solder pads', colour: '#ff9a3c', round: false },
  part: { one: 'part', many: 'Parts', colour: '#ffe600', round: false },
};
export const KINDS = Object.keys(KIND);
export const SIDES = ['top', 'bottom'];

const num = (v, other = 0) => (v === '' || v == null || !Number.isFinite(+v) ? other : +v);
const two = (v) => (v === '' || v == null ? '' : (+v).toFixed(2));

/** What the server sends, with numbers as numbers. */
export function read(d) {
  const box = (r, ref) => ({ ref, side: r.side || 'top', x0: num(r.x0_mm), y0: num(r.y0_mm), x1: num(r.x1_mm), y1: num(r.y1_mm) });
  const auto = d.auto.map((a) => ({ id: a.id, side: a.side, kind: a.kind === 'smallpad' ? 'testpad' : a.kind,
    x: num(a.x_mm), y: num(a.y_mm), w: num(a.w_mm, 0.6), h: num(a.h_mm, 0.6) }));
  const pins = d.pins.map((p) => ({ ref: p.ref, pad: p.pad, side: p.side, x: num(p.x_mm), y: num(p.y_mm), w: num(p.w_mm), h: num(p.h_mm),
    net: p.net || '', name: p.function || '' }));
  const known = [...d.known.map((r) => box(r, r.ref)), ...d.boxes.map((r) => box(r, r.name))];
  return { ...d, auto, pins, known, review: withIds(d.review, auto) };
}

// ------------------------------------------------------------------ the list and its corrections

const row = (action, side, id, more = {}) => ({ action, side, kind: '', id, x_mm: '', y_mm: '', w_mm: '', h_mm: '', note: '', ...more });

/** Every added item gets a number of its own, the same one find_features.py gives it. */
export function withIds(review, auto) {
  const taken = new Set([...auto.map((a) => a.id), ...review.filter((r) => r.action === 'add').map((r) => r.id)]);
  let n = 0;
  return review.map((r) => {
    if (r.action !== 'add') return r;
    n += 1;
    if (r.id) return r;
    while (taken.has(`${r.side[0]}a${n}`)) n += 1;
    const id = `${r.side[0]}a${n}`;
    taken.add(id);
    return { ...r, id };
  });
}

/** The list as it stands after the corrections. Removed items stay in it, marked. `names` are those in the final lists;
    a name given by hand counts at once. The label is what a person sees: the name, or the number of the item. */
export function items(auto, review, names = {}) {
  const removed = new Set();
  const changed = new Map();
  const given = new Map(review.filter((r) => r.action === 'name').map((r) => [r.id, r.note]));
  const named = (i) => ({ ...i, given: given.get(i.id) || '', label: given.get(i.id) || (i.kind !== 'via' && names[i.id]) || i.id });
  for (const r of review) {
    if (r.action === 'remove') removed.add(r.id);
    else if (r.action === 'retype') changed.set(r.id, r);
  }
  const out = auto.map((a) => {
    const c = changed.get(a.id);
    const now = { ...a, by: 'auto', removed: removed.has(a.id), changed: !!c, note: c?.note || '' };
    return named(c ? { ...now, kind: c.kind === 'smallpad' ? 'testpad' : c.kind, w: num(c.w_mm, a.w), h: num(c.h_mm, a.h) } : now);
  });
  for (const r of review) {
    if (r.action !== 'add') continue;
    out.push(named({ id: r.id, side: r.side, kind: r.kind === 'smallpad' ? 'testpad' : r.kind, x: num(r.x_mm), y: num(r.y_mm),
      w: num(r.w_mm, 0.6), h: num(r.h_mm, 0.6), by: 'hand', removed: false, changed: false, note: r.note || '' }));
  }
  return out;
}

export function add(review, auto, { side, kind, x, y, w, h }) {
  const used = [...auto.map((a) => a.id), ...review.map((r) => r.id)]
    .map((id) => new RegExp(`^${side[0]}a(\\d+)$`).exec(id)).filter(Boolean).map((m) => +m[1]);
  const id = `${side[0]}a${Math.max(0, ...used) + 1}`;
  return [...review, row('add', side, id, { kind, x_mm: two(x), y_mm: two(y), w_mm: two(w), h_mm: two(h), note: 'added by hand' })];
}

export function remove(review, item) {
  const rest = review.filter((r) => r.id !== item.id);
  return item.by === 'hand' ? rest : [...rest, row('remove', item.side, item.id, { note: 'removed by hand' })];
}

export const restore = (review, item) => review.filter((r) => !(r.action === 'remove' && r.id === item.id));

export function change(review, item, kind) {
  const round = Math.max(0.8, Math.min(item.w, item.h));
  const [w, h] = kind === 'via' ? [0.6, 0.6] : kind === 'testpad' ? [round, round] : [item.w, item.h];
  if (item.by === 'hand') return review.map((r) => (r.action === 'add' && r.id === item.id ? { ...r, kind, w_mm: two(w), h_mm: two(h) } : r));
  return [...review.filter((r) => !(r.action === 'retype' && r.id === item.id)),
    row('retype', item.side, item.id, { kind, w_mm: two(w), h_mm: two(h), note: 'changed by hand' })];
}

/** Give an item the name printed on the board; an empty one gives its number back. */
export function rename(review, item, name) {
  const rest = review.filter((r) => !(r.action === 'name' && r.id === item.id));
  return name.trim() ? [...rest, row('name', item.side, item.id, { note: name.trim() })] : rest;
}

/** Why a name cannot be used, or nothing. */
export function badName(name, item, list, pins) {
  const n = name.trim().toLowerCase();
  if (!n) return '';
  if (!/^[a-z0-9_.+-]{1,20}$/.test(n)) return 'Use up to 20 letters, digits, dots and dashes.';
  if (pins.some((p) => p.ref.toLowerCase() === n) || list.some((i) => i.id !== item.id && !i.removed && i.given.toLowerCase() === n)) return `There is already a ${name.trim()}.`;
  return '';
}

/** One line of undo for corrections and readings together. */
export class History {
  #done = [];
  #undone = [];
  push(step) {
    this.#done.push(step);
    if (this.#done.length > 500) this.#done.shift();
    this.#undone = [];
  }
  undo() { return this.#move(this.#done, this.#undone); }
  redo() { return this.#move(this.#undone, this.#done); }
  get canUndo() { return this.#done.length > 0; }
  get canRedo() { return this.#undone.length > 0; }
  /** After a list was changed by something else, the older steps no longer fit it. */
  forget(what) {
    this.#done = this.#done.filter((s) => s.what !== what);
    this.#undone = this.#undone.filter((s) => s.what !== what);
  }
  #move(from, to) {
    const step = from.pop();
    if (!step) return null;
    to.push(step);
    return step;
  }
}

/** What the lists show by themselves: a via that is there on one side only, and the same thing found twice. */
export function doubtful(list, known, width, height) {
  const out = [];
  const here = list.filter((i) => !i.removed);
  const near = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  here.forEach((i, n) => {
    const at = { id: i.id, side: i.side, x: i.x, y: i.y, kind: 'info' };
    if (i.x < 0 || i.y < 0 || i.x > width || i.y > height) {
      out.push({ ...at, kind: 'warning', text: `${i.label} lies off the board.` });
    } else if (here.slice(0, n).some((o) => o.side === i.side && o.kind === i.kind && near(o, i) < 0.3)) {
      out.push({ ...at, kind: 'warning', text: `${i.label} is on top of another ${KIND[i.kind].one}.` });
    } else if (i.kind === 'via' && !here.some((o) => o.kind === 'via' && o.side !== i.side && near(o, i) < 0.7)) {
      const other = i.side === 'top' ? 'bottom' : 'top';
      const covered = known.some((k) => k.side === other && i.x > k.x0 - 0.3 && i.x < k.x1 + 0.3 && i.y > k.y0 - 0.3 && i.y < k.y1 + 0.3)
        || here.some((o) => o.side === other && o.kind === 'part' && Math.abs(o.x - i.x) < o.w / 2 + 0.3 && Math.abs(o.y - i.y) < o.h / 2 + 0.3);
      if (!covered) out.push({ ...at, kind: 'warning', text: `${i.label} has no partner on the ${other}, so no trace goes through it. Add the one there, or remove this one.` });
    }
  });
  return out;
}

// ------------------------------------------------------------------ pointing at things

export function hit(list, side, x, y, slack) {
  let best = null;
  let least = Infinity;
  for (const i of list) {
    const dx = Math.abs(x - i.x);
    const dy = Math.abs(y - i.y);
    if (i.side !== side || dx > i.w / 2 + slack || dy > i.h / 2 + slack) continue;
    const d = Math.hypot(dx, dy) + (i.kind === 'part' ? 1 : 0);
    if (d < least) [best, least] = [i, d];
  }
  return best;
}

export const onSide = (thing, side) => thing.side === side || thing.side === 'both';
export const pinLabel = (p) => `${p.ref} pin ${p.pad}`;

/** The point a reading is taken at: a pin, a via or pad, or just the spot. */
export function endpoint({ side, x, y, pins, items: list, slack }) {
  const pin = pins.filter((p) => onSide(p, side) && Math.abs(x - p.x) <= p.w / 2 + 0.08 && Math.abs(y - p.y) <= p.h / 2 + 0.08)
    .sort((a, b) => Math.hypot(x - a.x, y - a.y) - Math.hypot(x - b.x, y - b.y))[0];
  if (pin) return { side, x: pin.x, y: pin.y, label: pinLabel(pin) };
  const i = hit(list.filter((q) => q.kind !== 'part' && !q.removed), side, x, y, slack);
  if (i) return { side, x: i.x, y: i.y, label: `${KIND[i.kind].one} ${i.label} at ${i.x.toFixed(1)}, ${i.y.toFixed(1)}` };
  return { side, x, y, label: `point ${x.toFixed(2)}, ${y.toFixed(2)} (${side})` };
}

export const samePair = (p, a, b) => (p.a_label === a.label && p.b_label === b.label) || (p.a_label === b.label && p.b_label === a.label);

export function record(probes, a, b, result, ohms, time) {
  const n = 1 + Math.max(0, ...probes.map((p) => parseInt(String(p.id).replace(/\D/g, ''), 10) || 0));
  return [...probes.filter((p) => !samePair(p, a, b)), {
    id: `M${n}`, a_side: a.side, a_x_mm: a.x.toFixed(3), a_y_mm: a.y.toFixed(3), a_label: a.label,
    b_side: b.side, b_x_mm: b.x.toFixed(3), b_y_mm: b.y.toFixed(3), b_label: b.label, result, ohms: String(ohms || ''), note: '', time }];
}

// ------------------------------------------------------------------ searching

/** Items, pins, parts and positions for what somebody typed, best first. */
export function find(query, { items: list, pins, parts, width, height }) {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const spot = /^(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)$/.exec(q);
  const block = /^c(\d+)[ ,]*r(\d+)$/.exec(q);
  if (spot || block) {
    const [x, y] = spot ? [+spot[1], +spot[2]] : [+block[1] * 10 + 5, +block[2] * 10 + 5];
    if (x < 0 || y < 0 || x > width || y > height) return [];
    return [{ label: spot ? `${x}, ${y} mm` : `Block ${q}`, detail: 'position on the board', side: '', x, y, icon: 'target' }];
  }
  const out = [];
  const as = (text) => { const t = text.toLowerCase(); return t === q ? 0 : t.startsWith(q) ? 1 : t.includes(q) ? 2 : 9; };
  const put = (rank, r) => { if (rank < 9) out.push({ ...r, rank }); };
  for (const p of parts) put(as(p.ref), { label: p.ref, detail: 'part you named', side: p.side, x: p.x, y: p.y, icon: 'chip' });
  for (const p of pins) {
    const label = pinLabel(p);
    const said = [p.name, p.net && `net ${p.net}`].filter(Boolean).join(', ');
    put(Math.min(as(label), as(`${p.ref}.${p.pad}`), p.name ? as(p.name) + 0.2 : 9, p.net ? as(p.net) + 0.4 : 9),
      { label, detail: said || 'pin', side: p.side, x: p.x, y: p.y, icon: 'pin' });
  }
  for (const i of list) {
    put(Math.min(as(i.label), as(i.id)), { label: i.label, detail: [KIND[i.kind].one, i.label !== i.id && i.id, i.removed && 'removed'].filter(Boolean).join(', '), side: i.side, x: i.x, y: i.y, id: i.id, icon: i.kind });
  }
  const tail = (t) => +(/(\d+)\D*$/.exec(t)?.[1] ?? 0);
  return out.sort((a, b) => a.rank - b.rank || a.label.length - b.label.length || tail(a.label) - tail(b.label)).slice(0, 200);
}

/** Letters in order, as in VS Code's lists. Gives [{ item, marks }], best first. */
export function rank(query, list, text) {
  const q = query.toLowerCase().replace(/\s+/g, '');
  if (!q) return list.map((item) => ({ item, marks: [] }));
  const out = [];
  for (const item of list) {
    const t = text(item).toLowerCase();
    const whole = t.indexOf(query.toLowerCase().trim());
    let marks = [];
    let points = 0;
    if (whole >= 0) {
      marks = Array.from({ length: query.trim().length }, (_, k) => whole + k);
      points = 100 + (whole === 0 || /\W/.test(t[whole - 1]) ? 20 : 0);
    } else {
      let from = 0;
      for (const c of q) {
        // the start of a word is what people type first
        let k = -1;
        for (let j = from; j < t.length; j += 1) if (t[j] === c && (j === 0 || /\W/.test(t[j - 1]))) { k = j; break; }
        if (k < 0) k = t.indexOf(c, from);
        if (k < 0) { marks = null; break; }
        points += k === 0 || /\W/.test(t[k - 1]) ? 8 : marks.at(-1) === k - 1 ? 4 : 0;
        marks.push(k);
        from = k + 1;
      }
    }
    if (marks) out.push({ item, marks, points: points - t.length / 100 });
  }
  return out.sort((a, b) => b.points - a.points);
}

// ------------------------------------------------------------------ the view: s pixels per mm, x and y where 0, 0 is

export const toScreen = (v, x, y) => [v.x + x * v.s, v.y + y * v.s];
export const toBoard = (v, px, py) => [(px - v.x) / v.s, (py - v.y) / v.s];

export function fit({ w, h }, { width, height }) {
  const s = Math.max(2, Math.min(w / (width + 4), h / (height + 4)));
  return { s, x: (w - width * s) / 2, y: (h - height * s) / 2 };
}

export function zoom(v, by, px, py) {
  const [x, y] = toBoard(v, px, py);
  const s = Math.max(2, Math.min(400, v.s * by));
  return { s, x: px - x * s, y: py - y * s };
}

export const centre = (v, { w, h }, x, y) => ({ s: v.s, x: w / 2 - x * v.s, y: h / 2 - y * v.s });

/** A view with two points in it, not closer than usual: where the two leads go. */
export function around(size, a, b, board) {
  const s = Math.max(Math.min(fit(size, board).s, 34), Math.min(34, (size.w - 160) / Math.max(1, Math.abs(a.x - b.x)), (size.h - 160) / Math.max(1, Math.abs(a.y - b.y))));
  return centre({ s }, size, (a.x + b.x) / 2, (a.y + b.y) / 2);
}

/** How well the picture alone does against the multimeter: the honest measure of the net list. */
export function agreement({ agree, disagree, unknown }) {
  const of = agree + disagree;
  if (!of && !unknown) return '';
  return `The picture alone agrees with ${agree} of ${of} reading${of === 1 ? '' : 's'}.${unknown ? ` For ${unknown} more it shows no copper at one end.` : ''}`;
}

// ------------------------------------------------------------------ keys

/** "Ctrl+Shift+P" for a key press. Cmd on a Mac counts as Ctrl. Empty for a key that only changes others. */
export function keyOf(e) {
  let key = e.key === ' ' ? 'Space' : e.key;
  if (['Shift', 'Control', 'Alt', 'Meta', 'AltGraph', 'Dead', 'Process', undefined].includes(key)) return '';
  const letter = key.length === 1 && key.toLowerCase() !== key.toUpperCase();
  if (letter) key = key.toUpperCase();
  const shift = e.shiftKey && (letter || key.length > 1);        // for a sign such as ? the shift is in the sign
  return [(e.ctrlKey || e.metaKey) && 'Ctrl', e.altKey && 'Alt', shift && 'Shift', key].filter(Boolean).join('+');
}
