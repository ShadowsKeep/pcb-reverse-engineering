// What the page knows, how it changes, and how it is saved.
import * as Me from './measure.js';
import * as M from './model.js';

export const S = {
  ready: false, board: null, auto: [], items: [], pins: [], known: [], steps: [], maps: {}, copper: {}, names: {},
  review: [], probes: [], measurements: [], version: { review: '0', probes: '0', measurements: '0' },
  side: 'top', tab: 'top', tabs: ['top', 'bottom'], place: 'board', open: { side: true, panel: false, details: true }, panel: 'problems',
  tool: 'select', picked: null, pin: null, hover: null, mark: null, view: null, fitted: true, views: {}, size: { w: 0, h: 0 },
  first: null, second: null, ohms: '', hints: [], plan: null, planFrom: '', planTo: '',
  step: '', skipped: new Set(), black: null, point: null, wantBlack: false, cursor: '', typed: { value: '', own: '', what: 'dc', expected: '', note: '' },
  trace: null, busy: '', checked: null, unfolded: new Set(['tools', 'found', 'via', 'show', 'new', 'plan', 'readings', 'traced', 'check', 'at', 'next', 'own', 'places', 'measured']),
  words: { search: '', settings: '', keys: '' }, saved: 'loading', savedAt: '', log: [], toasts: [], pictures: 0,
};
export const history = new M.History();
/** The lists that are saved, and what the server calls the version of each. */
const VERSION = { review: 'version', probes: 'probe_version', measurements: 'measurement_version' };

// ------------------------------------------------------------------ telling the page

const heard = [];
let due = false;
export const listen = (f) => heard.push(f);
/** Draw again, once, however many things changed. */
export function changed() {
  if (due) return;
  due = true;
  queueMicrotask(() => { due = false; heard.forEach((f) => f()); });
}

const clock = () => new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
export function log(text) {
  S.log.push(`${clock()}  ${text}`);
  if (S.log.length > 500) S.log.shift();
  changed();
}

let lastToast = 0;
/** A message in the corner. Errors stay until they are closed. */
export function toast(kind, text, does = null) {
  log(text);
  if (S.toasts.some((t) => t.text === text)) return;
  const t = { id: (lastToast += 1), kind, text, does };
  S.toasts.push(t);
  if (kind === 'info') setTimeout(() => closeToast(t.id), 6000);
  changed();
}
export function closeToast(id) {
  S.toasts = S.toasts.filter((t) => t.id !== id);
  changed();
}

// ------------------------------------------------------------------ talking to the server

export async function ask(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`The program answered ${r.status}.`);
  return r.json();
}
export const gone = 'The program behind this page does not answer. Is review_tool.py still running?';

export function take(d) {
  S.seen = JSON.stringify(d);
  const now = M.read(d);
  for (const k of ['board', 'auto', 'pins', 'known', 'steps', 'maps', 'copper', 'names', 'review', 'probes', 'measurements']) S[k] = now[k];
  for (const [what, name] of Object.entries(VERSION)) S.version[what] = now[name];
  S.parts = now.known.map((k) => ({ ref: k.ref, side: k.side, x: (k.x0 + k.x1) / 2, y: (k.y0 + k.y1) / 2 }));
  S.refs = [...new Set(now.pins.map((p) => p.ref))].sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  if (!S.refs.includes(S.planFrom)) S.planFrom = S.refs[0] || '';
  if (!S.refs.includes(S.planTo)) S.planTo = S.refs[1] || '';
  S.pinNames = new Map(now.pins.filter((p) => p.name).map((p) => [M.pinLabel(p), p.name]));
  refresh();
}

function refresh() {
  S.items = M.items(S.auto, S.review, S.names);
  if (S.picked && !S.items.some((i) => i.id === S.picked)) S.picked = null;
  changed();
}

/** Read the lists again: after a script has written them, or quietly when the person comes back to this window. */
export async function reload(quiet = false) {
  if (S.saved === 'saving' || S.saved === 'failed') return;
  try {
    const d = await ask('/api/state');
    const now = JSON.stringify(d);
    // after our own save the answer differs too: only the versions say if somebody else wrote as well
    const fresh = Object.entries(VERSION).filter(([what, name]) => d[name] !== S.version[what]).map(([what]) => what);
    const ours = !S.seen && !fresh.length;
    if (quiet && (now === S.seen || ours || S.saved === 'saving')) { S.seen = now; return; }
    fresh.forEach((what) => history.forget(what));
    take(d);
    S.checked = null;
    S.pictures += 1;
    log(quiet ? 'Something changed in the project folder: read again.' : 'Lists read again.');
  } catch { if (!quiet) toast('error', gone); }
}

const saving = {};
const again = {};
export const saveAll = () => Object.keys(VERSION).forEach(save);
export const unsaved = () => S.saved === 'saving' || S.saved === 'failed';

export async function save(what) {
  S.saved = 'saving';
  changed();
  if (saving[what]) { again[what] = true; return; }
  saving[what] = true;
  let done = false;
  try {
    const r = await fetch(`/api/${what}`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ base: S.version[what], rows: S[what] }) });
    const d = await r.json().catch(() => ({}));
    if (r.status === 409) {
      take(await ask('/api/state'));
      history.forget(what);
      again[what] = false;
      done = true;
      toast('warning', `${what}.csv was changed by something else, so it was read again. Please redo your last change.`);
    } else if (r.ok) {
      S.version[what] = d.version;
      S.savedAt = clock();
      S.stale = true;
      S.seen = '';
      done = true;
      if (what === 'review' && d.names && !again.review) { S.names = d.names; refresh(); }
      for (const line of d.lists || []) log(line);
      if (d.problem) toast('error', d.problem);
    } else {
      toast('error', `Not saved: ${d.reason || `the program answered ${r.status}.`}`, { text: 'Undo', run: undo });
    }
  } catch {
    toast('error', `Not saved. ${gone}`, { text: 'Try Again', run: () => save(what) });
  }
  saving[what] = false;
  S.saved = done ? 'saved' : 'failed';
  if (again[what]) { again[what] = false; save(what); }
  changed();
}

/** Every change to the corrections or the readings goes through here, so each can be undone. */
export function put(what, after, label) {
  if (after === S[what]) return;
  history.push({ what, before: S[what], after, label });
  apply(what, after, label);
}
function apply(what, rows, label) {
  S[what] = rows;
  if (S.trace) S.trace.old = true;
  log(label);
  refresh();
  save(what);
}
export function undo() {
  const s = history.undo();
  if (s) apply(s.what, s.before, `Undo: ${s.label}`);
}
export function redo() {
  const s = history.redo();
  if (s) apply(s.what, s.after, `Redo: ${s.label}`);
}

// ------------------------------------------------------------------ often needed

export const item = (id) => S.items.find((i) => i.id === id) || null;
/** A pin with the name its datasheet gives it, for showing only: saved labels stay "U1 pin 1". */
export function nice(label) {
  const name = S.pinNames.get(label);
  return name ? `${label} (${name.length > 28 ? `${name.slice(0, 27)}\u2026` : name})` : label;
}
export function problems() {
  if (!S.ready || !S.auto.length && !S.review.length) return [];
  const own = M.doubtful(S.items, S.known, S.board.width, S.board.height);
  const order = { error: 0, warning: 1, info: 2 };
  const off = S.measurements.filter((r) => Me.verdict(r) === 'off').map((r) => ({ kind: 'warning', side: r.side, x: +r.x_mm, y: +r.y_mm,
    text: `${nice(r.label)}: ${Me.show(r.value, r.what)} measured, ${Me.showExpected(r)} expected.` }));
  return [...(S.checked?.problems || []), ...own, ...off].sort((a, b) => order[a.kind] - order[b.kind]);
}
