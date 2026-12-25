// What the person can do. The menus, keys, buttons and the command list all end up here.
import * as Me from './measure.js';
import * as M from './model.js';
import * as Set_ from './settings.js';
import { S, ask, changed, gone, item, log, problems, put, toast } from './state.js';

// ------------------------------------------------------------------ tabs and places

export const PAGES = { welcome: 'Welcome', settings: 'Settings', keys: 'Keyboard Shortcuts' };
export const isSide = (tab) => M.SIDES.includes(tab);

export function openTab(tab) {
  if (isSide(tab)) return setSide(tab);
  if (!S.tabs.includes(tab)) S.tabs.push(tab);
  S.tab = tab;
  changed();
}

export function closeTab(tab) {
  const k = S.tabs.indexOf(tab);
  if (k < 0) return;
  S.tabs.splice(k, 1);
  if (S.tab === tab) {
    S.tab = S.tabs[Math.min(k, S.tabs.length - 1)] || '';
    if (isSide(S.tab)) S.side = S.tab;
  }
  changed();
}

export function setSide(side) {
  if (!S.tabs.includes(side)) S.tabs.splice(side === 'top' ? 0 : S.tabs.includes('top') ? 1 : 0, 0, side);
  if (side !== S.side) {
    S.views[S.side] = S.view;
    if (!Set_.get('board.keepPlace')) S.view = S.views[side] || null;
    S.side = side;
    S.hover = null;
    if (S.picked && item(S.picked)?.side !== side) S.picked = null;
    if (S.pin && !M.onSide(S.pin, side)) S.pin = null;
  }
  S.tab = side;
  changed();
}

export function openPlace(place) {
  const shown = S.open.side && S.place === place;
  S.place = place;
  S.open.side = !shown;
  changed();
}
export function showPlace(place) {
  S.place = place;
  S.open.side = true;
  changed();
}
export function toggle(part) {
  S.open[part] = !S.open[part];
  changed();
}
export function openPanel(name) {
  const shown = S.open.panel && S.panel === name;
  S.panel = name;
  S.open.panel = !shown;
  changed();
}

// ------------------------------------------------------------------ moving about

export function fit() {
  if (!isSide(S.tab)) setSide(S.side);
  S.view = M.fit(S.size, S.board);
  S.fitted = true;
  changed();
}
export function zoomBy(by) {
  S.fitted = false;
  S.view = M.zoom(S.view, by, S.size.w / 2, S.size.h / 2);
  changed();
}

/** Show a place on the board: { side, x, y, id }. */
export function goTo(to) {
  const side = to.side && to.side !== 'both' ? to.side : S.side;
  setSide(side);
  const near = Math.max(S.view?.s || 0, 34);
  if (to.x !== undefined && to.x !== null) {
    S.fitted = false;
    S.view = M.centre({ s: near }, S.size, to.x, to.y);
    S.mark = to.id ? null : { side, x: to.x, y: to.y };
  }
  if (to.id) pick(to.id);
  changed();
}

export function pick(id) {
  S.picked = id;
  S.renaming = null;
  S.pin = null;
  S.mark = null;
  changed();
}

function step(list, way, now) {
  if (!list.length) return null;
  return list[(now + way + list.length) % list.length];
}
const inOrder = (a, b) => Math.floor(a.y / 10) - Math.floor(b.y / 10) || Math.floor(a.x / 10) - Math.floor(b.x / 10) || a.y - b.y || a.x - b.x;
export function nextItem(way) {
  const list = S.items.filter((i) => i.side === S.side && !i.removed).sort(inOrder);
  const i = step(list, way, list.findIndex((q) => q.id === S.picked));
  if (i) goTo(i);
}
let atProblem = -1;
export function nextProblem(way) {
  const list = problems().filter((p) => p.x !== null && p.x !== undefined);
  if (!list.length) return toast('info', 'No problem with a place on the board.');
  atProblem = (atProblem + way + list.length) % list.length;
  S.open.panel = true;
  S.panel = 'problems';
  goTo(list[atProblem]);
}

// ------------------------------------------------------------------ tools and corrections

export const TOOLS = {
  select: { title: 'Select', icon: 'select', about: 'Click an item to pick it. Drag to move the board.' },
  via: { title: 'Add a Via', icon: 'via', about: 'Click where the via is.' },
  testpad: { title: 'Add a Test Pad', icon: 'testpad', about: 'Click the middle of the pad.' },
  pad: { title: 'Add a Solder Pad', icon: 'pad', about: 'Drag a box round the pad.' },
  part: { title: 'Add a Part', icon: 'part', about: 'Drag a box round the part.' },
  delete: { title: 'Remove Items', icon: 'trash', about: 'Click each item to remove it.' },
  trace: { title: 'Follow a Trace', icon: 'route', about: 'Click a piece of copper.' },
  probe: { title: 'Record a Reading', icon: 'meter', about: 'Click the first point, then the second.' },
  measure: { title: 'Measure a Point', icon: 'pulse', about: 'Click where the red lead goes.' },
};
export const isBox = (tool) => tool === 'pad' || tool === 'part';

export function setTool(tool) {
  if (tool !== 'probe') dropReading();
  S.tool = tool;
  if (!isSide(S.tab)) setSide(S.side);
  if (tool === 'probe') showPlace('readings');
  if (tool === 'trace') showPlace('traces');
  if (tool === 'measure') showPlace('measure');
  else S.wantBlack = false;
  changed();
}

export function addItem(kind, x, y, w, h) {
  if (x < 0 || y < 0 || x > S.board.width || y > S.board.height) return toast('info', 'Not added: that spot is off the board.');
  put('review', M.add(S.review, S.auto, { side: S.side, kind, x, y, w, h }), `Add a ${M.KIND[kind].one} at ${x.toFixed(1)}, ${y.toFixed(1)}`);
}
export function removeItem(i = item(S.picked)) {
  if (i && !i.removed) put('review', M.remove(S.review, i), `Remove ${i.label}`);
}
export function restoreItem(i = item(S.picked)) {
  if (i?.removed) put('review', M.restore(S.review, i), `Bring back ${i.label}`);
}
export function changeKind(kind, i = item(S.picked)) {
  if (i && !i.removed && i.kind !== kind) put('review', M.change(S.review, i, kind), `Change ${i.label} to a ${M.KIND[kind].one}`);
}

/** Typing the name printed on the board, in Details, as F2 does in VS Code. */
export function startRename(i = item(S.picked)) {
  if (!i || i.removed || i.kind === 'via') return;
  S.picked = i.id;
  S.open.details = true;
  S.renaming = { id: i.id, text: i.given || i.label };
  changed();
}
export function rename(name) {
  const i = item(S.renaming?.id);
  const bad = i && M.badName(name, i, S.items, S.pins);
  if (bad) return toast('warning', bad);
  S.renaming = null;
  if (i && name.trim() !== i.given && name.trim() !== i.label) put('review', M.rename(S.review, i, name), name.trim() ? `Name ${i.label} ${name.trim()}` : `Take the name ${i.label} away`);
  changed();
}

/** A click on the board with the tool in hand. */
export function clickAt(x, y) {
  const slack = Math.max(0.25, 6 / S.view.s);
  const list = S.items.filter((i) => !i.removed || Set_.get('board.removed'));
  const i = M.hit(list, S.side, x, y, slack);
  S.mark = null;
  if (S.tool === 'select') {
    S.picked = i?.id || null;
    const e = i ? null : M.endpoint({ side: S.side, x, y, pins: S.pins, items: [], slack });
    S.pin = e && !e.label.startsWith('point ') ? S.pins.find((p) => M.pinLabel(p) === e.label) : null;
    changed();
  } else if (S.tool === 'delete') {
    if (i) i.removed ? restoreItem(i) : removeItem(i);
  } else if (S.tool === 'via' || S.tool === 'testpad') {
    const d = Set_.get(`add.${S.tool}`);
    addItem(S.tool, x, y, d, d);
  } else if (S.tool === 'trace') return follow(x, y);
  const end = () => M.endpoint({ side: S.side, x, y, pins: S.pins, items: S.items, slack });
  if (S.tool === 'probe') pointAt(end());
  else if (S.tool === 'measure') leadAt(end());
}

// ------------------------------------------------------------------ readings

export function dropReading() {
  S.first = S.second = null;
  S.ohms = '';
  S.hints = [];
  changed();
}
export function pointAt(end) {
  if (end.x < 0 || end.y < 0 || end.x > S.board.width || end.y > S.board.height) return;
  if (!S.first || S.second) {
    S.first = end;
    S.second = null;
  } else if (end.label !== S.first.label || Math.hypot(end.x - S.first.x, end.y - S.first.y) > 0.05) S.second = end;
  changed();
}
export function startReading(end, hints = []) {
  setTool('probe');
  S.first = end;
  S.second = null;
  S.hints = hints;
  goTo(end);
}
function now() {
  const d = new Date();
  const two = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}`;
}
export function record(result) {
  if (!S.first || !S.second) return;
  const [a, b, ohms] = [S.first, S.second, S.ohms];
  dropReading();
  put('probes', M.record(S.probes, a, b, result, ohms, now()), `Reading: ${a.label} to ${b.label}, ${result === 'connected' ? 'connected' : 'not connected'}`);
}
export function deleteReading(id) {
  put('probes', S.probes.filter((p) => p.id !== id), `Delete reading ${id}`);
}

// ------------------------------------------------------------------ measuring

const HELP = 'Type a number, such as 3.3, 4k7 or 120 mA, or OL when the meter shows that nothing gets through.';
const onBoard = (end) => end.x >= 0 && end.y >= 0 && end.x <= S.board.width && end.y <= S.board.height;

/** The place to measure now: the one picked, or the next that is still to do. */
export const current = () => S.measurements.find((r) => r.id === S.step) || Me.next(S.measurements, S.skipped);
/** Where the black lead is for a point of your own: chosen by hand, or as in the last measurement. */
export function blackLead() {
  const had = S.measurements.filter((q) => q.ref_label);
  const r = had.findLast((q) => q.ref_side === S.side) || had.at(-1);
  return S.black || (r ? { side: r.ref_side, x: +r.ref_x_mm, y: +r.ref_y_mm, label: r.ref_label } : null);
}

export function showStep(id = current()?.id) {
  const r = S.measurements.find((q) => q.id === id);
  S.step = r?.id || '';
  S.typed.value = r ? Me.show(r.value, r.what) : '';
  S.picked = S.pin = S.mark = null;
  showPlace('measure');
  if (!r) return;
  if (S.tool === 'measure') setTool('select');   // the leads on the board are those of this step now
  S.cursor = 'value';                            // the leads are in both hands: the field is ready for typing
  setSide(r.side);
  S.fitted = false;
  const red = { x: +r.x_mm, y: +r.y_mm };
  S.view = M.around(S.size, red, r.ref_side === r.side ? { x: +r.ref_x_mm, y: +r.ref_y_mm } : red, S.board);
}
export function planMeasuring() {
  showPlace('measure');
  const b = S.black;
  const query = b ? `?side=${b.side}&x=${b.x.toFixed(3)}&y=${b.y.toFixed(3)}&label=${encodeURIComponent(b.label)}` : '';
  return wait('Looking for the places to measure. The first time takes about 15 seconds.', `/api/measure${query}`, (d) => {
    const list = Me.withPlan(S.measurements, d.rows);
    if (list === S.measurements) return toast('info', 'Every place worth measuring is in the list already.');
    put('measurements', list, `List ${list.length - S.measurements.length} places to measure`);
    S.skipped.clear();
    showStep(Me.next(S.measurements, S.skipped)?.id);
  }, (d) => {
    if (d.need !== 'ground') return;
    setTool('measure');
    S.wantBlack = true;
  });
}
export function saveValue() {
  const r = current();
  const value = Me.readValue(S.typed.value);
  if (!r) return;
  if (value === null) return toast('warning', HELP);
  put('measurements', Me.fillIn(S.measurements, r.id, { value, time: now() }), `${Me.WHAT[r.what].title} at ${r.label}: ${Me.show(value, r.what)}`);
  S.step = '';
  showStep();
}
export function skipStep() {
  const r = current();
  if (!r) return;
  S.skipped.add(r.id);
  S.step = '';
  showStep();
}
export function leadAt(end) {
  if (!onBoard(end)) return;
  if (S.wantBlack || !blackLead()) {
    S.black = end;
    S.wantBlack = false;
  } else {
    S.point = end;
    S.cursor = 'own';
  }
  changed();
}
export function measureHere(end) {
  setTool('measure');
  S.point = end;
  S.cursor = 'own';
  goTo(end);
}
export function moveBlack() {
  setTool('measure');
  S.wantBlack = true;
}
export function savePoint() {
  const { own, what, expected, note } = S.typed;
  const value = own.trim() ? Me.readValue(own) : '';
  const hope = Me.readExpected(expected);
  if (value === null || hope === null) return toast('warning', HELP);
  if (!S.point) return;
  put('measurements', Me.addPoint(S.measurements, { what, end: S.point, black: blackLead(), value, expected: hope, note: note.trim(), time: value ? now() : '' }),
    `${Me.WHAT[what].title} at ${S.point.label}${value ? `: ${Me.show(value, what)}` : ''}`);
  S.point = null;
  Object.assign(S.typed, { own: '', expected: '', note: '' });
}
export function deleteMeasurement(id) {
  if (S.step === id) S.step = '';
  put('measurements', S.measurements.filter((r) => r.id !== id), `Delete measurement ${id}`);
}

// ------------------------------------------------------------------ what is joined to what

let asked = 0;
async function wait(text, path, then, refused) {
  const mine = (asked += 1);
  S.busy = text;
  changed();
  try {
    const d = await ask(path);
    if (mine !== asked) return;                  // something newer was asked for in the meantime
    if (d.ok === false) { toast('warning', d.reason); refused?.(d); }
    else then(d);
  } catch { toast('error', gone); }
  if (mine === asked) S.busy = '';
  changed();
}

export function follow(x, y, side = S.side) {
  showPlace('traces');
  S.trace = null;
  return wait('Following the trace. The first time takes about 15 seconds.',
    `/api/trace?side=${side}&x=${x.toFixed(3)}&y=${y.toFixed(3)}&vias=${Set_.get('trace.vias') ? 1 : 0}`, (d) => {
      const pictures = {};
      for (const s of M.SIDES) {
        if (!d[s]) continue;
        pictures[s] = new Image();
        pictures[s].onload = changed;
        pictures[s].src = d[s];
      }
      S.trace = { ...d, pictures, from: { x, y, side } };
    });
}
export function clearTrace() {
  S.trace = null;
  changed();
}
export function makePlan() {
  if (!S.planFrom || !S.planTo || S.planFrom === S.planTo) return toast('info', 'Pick two different parts.');
  const [from, to] = [S.planFrom, S.planTo];
  return wait('Planning. The first time takes about 15 seconds.', `/api/plan?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`,
    (d) => { S.plan = { from, to, rows: d.plan }; });
}
export function checkAll() {
  S.open.panel = true;
  S.panel = 'problems';
  return wait('Checking the traces and readings. The first time takes about 15 seconds.', '/api/problems', (d) => {
    S.checked = d;
    S.stale = false;
    log(`Checked: ${d.problems.length} to look at. Self-check ${d.verdict || 'not possible yet'}. ${M.agreement(d.readings)}`.trim());
  });
}

export function flip(key) {
  Set_.set(key, !Set_.get(key));
  if (key === 'board.copper' && Set_.get(key) && !S.copper[S.side]) toast('info', 'There is no copper picture yet: run map_traces.py.');
  if (key === 'trace.vias' && S.trace) follow(S.trace.from.x, S.trace.from.y, S.trace.from.side);
  changed();
}

/** Escape: out of what is in hand first, then out of what is picked. */
export function escape() {
  if (S.first) return dropReading();
  if (S.point) { S.point = null; return changed(); }
  if (S.tool !== 'select') return setTool('select');
  if (S.trace) return clearTrace();
  S.picked = S.pin = S.mark = null;
  changed();
}
