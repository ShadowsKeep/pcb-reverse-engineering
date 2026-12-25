// Everything the editor can do, once. Menus, keys, the command list and right-click menus are made from this.
import * as A from './actions.js';
import { KIND, KINDS } from './model.js';
import { SETTINGS, get, set } from './settings.js';
import { S, changed, history, item, problems, redo, reload, undo } from './state.js';

const DOCS = 'https://github.com/ShadowsKeep/pcb-reverse-engineering';
const onBoard = () => A.isSide(S.tab);
const picked = () => (item(S.picked) && !item(S.picked).removed ? item(S.picked) : null);
const list = [];
/** keys: "Ctrl+Z" or a list of them. when: can it be done now. on: is it switched on (gives a tick). plain: a key without
    Ctrl, which must not fire while typing. */
const add = (id, title, keys, run, more = {}) => list.push({ id, title, keys: [keys].flat().filter(Boolean), run, ...more });

add('view.commands', 'View: Show All Commands', ['Ctrl+Shift+P', 'F1'], () => ui.pick('>'));
add('go.to', 'Go: Go to Item, Pin or Position...', 'Ctrl+P', () => ui.pick(''));
add('go.top', 'Go: Top Side', '1', () => A.setSide('top'));
add('go.bottom', 'Go: Bottom Side', '2', () => A.setSide('bottom'));
add('go.other', 'Go: Other Side', 'X', () => A.setSide(S.side === 'top' ? 'bottom' : 'top'));
add('go.next', 'Go: Next Item', 'N', () => A.nextItem(1), { when: () => onBoard() && !S.second });
add('go.previous', 'Go: Previous Item', 'Shift+N', () => A.nextItem(-1), { when: onBoard });
add('go.nextProblem', 'Go: Next Problem', 'F8', () => A.nextProblem(1));
add('go.previousProblem', 'Go: Previous Problem', 'Shift+F8', () => A.nextProblem(-1));

const keyFor = { select: 'S', via: 'V', testpad: 'T', pad: 'A', part: 'P', delete: 'D', trace: 'W', probe: 'M', measure: 'E' };
for (const [id, t] of Object.entries(A.TOOLS)) {
  add(`tool.${id}`, `Tool: ${t.title}`, keyFor[id], () => A.setTool(id), { on: () => S.tool === id, icon: t.icon });
}

add('edit.undo', 'Edit: Undo', 'Ctrl+Z', undo, { when: () => history.canUndo });
add('edit.redo', 'Edit: Redo', ['Ctrl+Y', 'Ctrl+Shift+Z'], redo, { when: () => history.canRedo });
add('edit.remove', 'Edit: Remove Item', ['Delete', 'Backspace'], () => A.removeItem(), { when: () => !!picked() });
add('edit.name', 'Edit: Rename...', 'F2', () => { A.startRename(); ui.focus('name'); }, { when: () => !!picked() && picked().kind !== 'via' });
add('edit.restore', 'Edit: Bring Item Back', '', () => A.restoreItem(), { when: () => !!item(S.picked)?.removed });
for (const k of KINDS) {
  add(`edit.${k}`, `Edit: Change Item to a ${KIND[k].one.replace(/\b\w/g, (c) => c.toUpperCase())}`, '', () => A.changeKind(k),
    { when: () => !!picked() && picked().kind !== k });
}
add('edit.escape', 'Edit: Let Go', 'Escape', A.escape, { hidden: true });

add('reading.yes', 'Reading: It Beeps, Connected', 'Y', () => A.record('connected'), { when: () => !!S.second });
add('reading.no', 'Reading: No Beep, Not Connected', 'N', () => A.record('open'), { when: () => !!S.second });
add('reading.plan', 'Reading: Plan Readings Between Two Parts', '', () => { A.showPlace('readings'); S.unfolded.add('plan'); changed(); });
add('measure.plan', 'Measuring: Make a List', '', A.planMeasuring);
add('trace.check', 'Traces: Check Everything', '', A.checkAll);
add('trace.clear', 'Traces: Clear the Trace', '', A.clearTrace, { when: () => !!S.trace });

add('view.board', 'View: Show Board', 'Ctrl+Shift+E', () => A.showPlace('board'));
add('view.search', 'View: Show Search', 'Ctrl+Shift+F', () => { A.showPlace('search'); ui.focus('search'); });
add('view.readings', 'View: Show Readings', '', () => A.showPlace('readings'));
add('view.measure', 'View: Show Measuring', '', () => A.showPlace('measure'));
add('view.traces', 'View: Show Traces', '', () => A.showPlace('traces'));
add('view.problems', 'View: Problems', 'Ctrl+Shift+M', () => A.openPanel('problems'));
add('view.table', 'View: Readings Table', '', () => A.openPanel('readings'));
add('view.measured', 'View: Measurements Table', '', () => A.openPanel('measured'));
add('view.output', 'View: Output', '', () => A.openPanel('output'));
add('view.side', 'View: Primary Side Bar', 'Ctrl+B', () => A.toggle('side'), { on: () => S.open.side });
add('view.panel', 'View: Panel', 'Ctrl+J', () => A.toggle('panel'), { on: () => S.open.panel });
add('view.details', 'View: Secondary Side Bar', 'Ctrl+Alt+B', () => A.toggle('details'), { on: () => S.open.details });
add('view.fit', 'View: Fit the Board', 'F', A.fit);
add('view.in', 'View: Zoom In', ['+', '='], () => A.zoomBy(1.25), { when: onBoard });
add('view.out', 'View: Zoom Out', '-', () => A.zoomBy(0.8), { when: onBoard });
const quick = { 'board.copper': 'C', 'board.grid': 'G', 'board.numbers': 'L' };
for (const s of SETTINGS.filter((q) => typeof q.first === 'boolean' && q.key.startsWith('board.'))) {
  add(`set.${s.key}`, `Board: ${s.title}`, quick[s.key], () => A.flip(s.key), { on: () => get(s.key), short: s.title });
}
for (const v of ['system', 'dark', 'light']) {
  add(`look.${v}`, `Look: ${v === 'system' ? 'Follow the System' : v === 'dark' ? 'Dark' : 'Light'} Colours`, '', () => { set('look.theme', v); changed(); },
    { on: () => get('look.theme') === v });
}

add('file.reload', 'File: Read the Lists Again', '', () => reload());
add('file.settings', 'File: Settings', 'Ctrl+,', () => A.openTab('settings'));
add('file.close', 'File: Close Tab', 'Ctrl+F4', () => A.closeTab(S.tab), { when: () => !!S.tab });
add('help.welcome', 'Help: Welcome', '', () => A.openTab('welcome'));
add('help.keys', 'Help: Keyboard Shortcuts', 'Ctrl+K Ctrl+S', () => A.openTab('keys'));
add('help.docs', 'Help: Documentation', '', () => window.open(`${DOCS}#readme`, '_blank', 'noopener'));
add('help.issue', 'Help: Report a Problem', '', () => window.open(`${DOCS}/issues/new/choose`, '_blank', 'noopener'));

export const COMMANDS = list;
const byId = new Map(list.map((c) => [c.id, c]));
export const command = (id) => byId.get(id);
export const can = (c) => !c.when || c.when();
export const shortTitle = (c) => c.short || c.title.replace(/^[^:]+: /, '');
export function run(id) {
  const c = byId.get(id);
  if (c && can(c)) c.run();
}

/** The frame puts in what commands need from it: the pick list and the focus. */
export const ui = { pick() {}, focus() {} };

export const MENUS = [
  ['File', ['file.reload', '', 'file.settings', 'help.keys', '', 'file.close']],
  ['Edit', ['edit.undo', 'edit.redo', '', 'edit.name', 'edit.remove', 'edit.restore', '', ...KINDS.map((k) => `edit.${k}`)]],
  ['View', ['view.commands', '', 'view.board', 'view.search', 'view.readings', 'view.measure', 'view.traces', '', 'view.problems', 'view.table', 'view.measured', 'view.output', '',
    'view.side', 'view.panel', 'view.details', '', 'view.in', 'view.out', 'view.fit']],
  ['Board', [...SETTINGS.filter((s) => s.key.startsWith('board.') && typeof s.first === 'boolean').map((s) => `set.${s.key}`)]],
  ['Go', ['go.to', '', 'go.top', 'go.bottom', 'go.other', '', 'go.next', 'go.previous', '', 'go.nextProblem', 'go.previousProblem']],
  ['Tools', [...Object.keys(A.TOOLS).map((t) => `tool.${t}`), '', 'reading.plan', 'measure.plan', 'trace.check', 'trace.clear']],
  ['Help', ['help.welcome', 'help.keys', '', 'help.docs', 'help.issue', '', 'look.system', 'look.dark', 'look.light']],
];

// ------------------------------------------------------------------ keys

const typing = (e) => /^(INPUT|SELECT|TEXTAREA)$/.test(e.target?.tagName) && !['checkbox', 'radio'].includes(e.target.type);
let begun = '';
/** Run what a key press stands for. Gives back true when it was one of ours. */
export function press(e, key) {
  if (!key) return false;
  const whole = begun ? `${begun} ${key}` : key;
  const waited = begun;
  begun = '';
  S.chord = '';
  if (!waited && typing(e) && !/^(Ctrl|Alt|F\d)/.test(key) && key !== 'Escape') return false;
  const c = list.find((q) => q.keys.includes(whole) && can(q));
  if (c) {
    c.run();
    changed();
    return true;
  }
  if (!waited && list.some((q) => q.keys.some((k) => k.startsWith(`${whole} `)))) {
    begun = whole;
    S.chord = `(${whole}) was pressed. Waiting for the second key.`;
    changed();
    return true;
  }
  if (waited) {
    S.chord = `(${whole}) is not a command.`;
    changed();
    return true;
  }
  return list.some((q) => q.keys.includes(whole) && !/^.$/.test(whole) && /^Ctrl/.test(whole));
}

/** The number on the Traces icon: what is worth a look. */
export const worth = () => problems().filter((p) => p.kind !== 'info').length;
