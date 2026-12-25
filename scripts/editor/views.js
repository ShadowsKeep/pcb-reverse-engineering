// The side bars, the panel and the pages.
import * as A from './actions.js';
import { COMMANDS, can, command, run, shortTitle } from './commands.js';
import { h, icon } from './dom.js';
import * as Me from './measure.js';
import * as M from './model.js';
import { button, iconButton, note, openMenu, row, section, tool } from './parts.js';
import { SETTINGS, get, isChanged, set } from './settings.js';
import { S, changed, item, nice, problems, toast } from './state.js';

const mm = (v) => (+v).toFixed(2);
const field = (key, label, placeholder, more = {}) => h('input', { class: 'field', type: 'text', 'data-key': key, 'aria-label': label, placeholder, spellcheck: 'false', ...more });
export const itemMenu = (i) => (i.removed ? ['edit.restore'] : [...(i.kind === 'via' ? [] : ['edit.name', '']), ...M.KINDS.map((k) => `edit.${k}`), '', 'edit.remove', '',
  { text: 'Follow the Trace Here', run: () => A.follow(i.x, i.y, i.side) },
  { text: 'Start a Reading Here', off: i.kind === 'part', run: () => A.startReading(M.endpoint({ side: i.side, x: i.x, y: i.y, pins: [], items: [i], slack: 0.1 })) },
  { text: 'Measure Here', off: i.kind === 'part', run: () => A.measureHere(M.endpoint({ side: i.side, x: i.x, y: i.y, pins: [], items: [i], slack: 0.1 })) }]);

// ------------------------------------------------------------------ side bar: board

function itemRow(i, depth) {
  return row({ key: `item:${i.side}:${i.id}`, icon: i.kind, colour: i.removed ? undefined : M.KIND[i.kind].colour, text: i.label, dim: `${i.x.toFixed(1)}, ${i.y.toFixed(1)}${i.by === 'hand' ? ', by hand' : i.changed ? ', changed' : ''}`,
    on: i.id === S.picked, depth, click: () => A.goTo(i), tone: i.removed ? 'off' : undefined, menu: (e) => { A.pick(i.id); openMenu(itemMenu(i), e.clientX, e.clientY); } });
}
function boardView() {
  const here = S.items.filter((i) => i.side === S.side);
  const alive = here.filter((i) => !i.removed);
  const group = (id, title, name, colour, list) => {
    const open = S.unfolded.has(id);
    return [row({ key: `group:${id}`, icon: name, colour, text: title, hint: String(list.length), turn: open && list.length > 0, click: () => { if (open) S.unfolded.delete(id); else S.unfolded.add(id); changed(); } }),
      open && list.map((i) => itemRow(i, 1))];
  };
  const named = S.parts.filter((p) => p.side === S.side);
  const open = S.unfolded.has('named');
  return [
    section('tools', 'Tools', () => Object.entries(A.TOOLS).map(([id, t]) => row({ key: `t:${id}`, icon: t.icon, colour: M.KIND[id]?.colour, text: t.title, hint: command(`tool.${id}`).keys[0], on: S.tool === id, title: t.about, click: () => run(`tool.${id}`) }))),
    section('found', `On the ${S.side} side`, () => (S.auto.length || S.items.length ? [
      M.KINDS.map((k) => group(k, M.KIND[k].many, k, M.KIND[k].colour, alive.filter((i) => i.kind === k).sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true })))),
      named.length > 0 && [row({ key: 'group:named', icon: 'chip', text: 'Named parts', hint: String(named.length), turn: open, click: () => { if (open) S.unfolded.delete('named'); else S.unfolded.add('named'); changed(); } }),
        open && named.map((p) => row({ key: `named:${p.ref}`, icon: 'chip', text: p.ref, dim: `${p.x.toFixed(1)}, ${p.y.toFixed(1)}`, depth: 1, click: () => A.goTo(p) }))],
      here.length > alive.length && group('removed', 'Removed', 'trash', undefined, here.filter((i) => i.removed)),
    ] : note('Nothing has been looked for yet. ', h('button', { type: 'button', class: 'link', on: { click: () => A.openTab('welcome') } }, 'See the steps'), '.')), { count: S.items.length ? alive.length : undefined }),
    section('show', 'Shown on the board', () => SETTINGS.filter((s) => s.key.startsWith('board.') && s.key !== 'board.keepPlace').map((s) => row({ key: `show:${s.key}`, text: s.title.replace(/^Show /, ''), checked: get(s.key), hint: command(`set.${s.key}`).keys[0], title: s.about, click: () => A.flip(s.key) }))),
  ];
}

// ------------------------------------------------------------------ side bar: search

function searchView() {
  const got = M.find(S.words.search, { items: S.items, pins: S.pins, parts: S.parts, width: S.board.width, height: S.board.height });
  return [
    h('div', { class: 'field-row' }, field('search', 'Search the board', 'tv12, U1 pin 3, VDD, or 12.5, 8', { value: S.words.search, on: {
      input: (e) => { S.words.search = e.target.value; changed(); },
      keydown: (e) => { if (e.key === 'Enter' && got[0]) A.goTo(got[0]); } } })),
    S.words.search.trim() ? [note(got.length ? `${got.length === 200 ? 'The first 200' : got.length} result${got.length === 1 ? '' : 's'}` : 'Nothing with that name or place.'),
      got.map((r) => row({ key: `found:${r.side}:${r.label}`, icon: r.icon, colour: M.KIND[r.icon]?.colour, text: r.label, dim: [r.detail, r.side].filter(Boolean).join(', '), on: r.id && r.id === S.picked, click: () => A.goTo(r) }))]
      : note('Finds items, chip pins by number, name or net, parts, positions in mm, and blocks such as c1 r0.'),
  ];
}

// ------------------------------------------------------------------ side bar: readings

const beeps = (p) => p.result === 'connected';
function readingRow(p) {
  return row({ key: `reading:${p.id}`, icon: beeps(p) ? 'ok' : 'open', colour: beeps(p) ? 'var(--c-ok)' : 'var(--c-error)', text: `${nice(p.a_label)} \u2013 ${nice(p.b_label)}`, dim: p.ohms ? `${p.ohms} \u03a9` : '', title: `${p.id}: ${beeps(p) ? 'connected' : 'not connected'}${p.time ? `, ${p.time}` : ''}`,
    click: () => A.goTo({ side: p.a_side, x: +p.a_x_mm, y: +p.a_y_mm }), more: iconButton('trash', 'Delete this reading', () => A.deleteReading(p.id)) });
}
function newReading() {
  if (S.tool !== 'probe') return h('div', { class: 'pad' }, button('Record a Reading', () => A.setTool('probe'), { keys: 'M', icon: 'meter' }), h('p', {}, 'Put your multimeter on continuity. Click the first point on the board, then the second, and say whether it beeps. You can change sides in between.'));
  const end = (n, e) => h('li', { class: e ? 'done' : '' }, e ? h('b', {}, nice(e.label)) : n === 1 ? 'Click the first point on the board' : 'Click the second point');
  const before = S.second && S.probes.find((p) => M.samePair(p, S.first, S.second));
  return h('div', { class: 'pad' }, h('ol', { class: 'ends' }, end(1, S.first), S.first && end(2, S.second)),
    S.second && [before && h('p', { class: 'dim' }, `Measured before: ${beeps(before) ? 'connected' : 'not connected'}. This one replaces it.`),
      h('div', { class: 'buttons' }, button('It Beeps', () => A.record('connected'), { keys: 'Y', title: 'Connected' }), button('No Beep', () => A.record('open'), { keys: 'N', quiet: true, title: 'Not connected' })),
      h('label', { class: 'stack' }, 'Resistance in ohms, if you measured it', h('input', { class: 'field', type: 'number', min: '0', step: 'any', 'data-key': 'ohms', value: S.ohms, on: { input: (e) => { S.ohms = e.target.value; } } }))],
    h('div', { class: 'buttons' }, button(S.first ? 'Start Over' : 'Stop', () => (S.first ? A.dropReading() : A.setTool('select')), { quiet: true, keys: 'Esc' })));
}
function planView() {
  if (S.refs.length < 2) return note('For a plan, name at least two parts in data/placement.csv and run export_kicad.py.');
  const pickPart = (key, label) => h('select', { class: 'field', 'aria-label': label, 'data-key': key, on: { change: (e) => { S[key] = e.target.value; changed(); } } }, S.refs.map((r) => h('option', { value: r, selected: r === S[key] }, r)));
  const plan = S.plan;
  const measured = (pin) => S.probes.some((p) => beeps(p) && [p.a_label, p.b_label].includes(`${plan.from} pin ${pin}`) && [p.a_label, p.b_label].some((l) => l.startsWith(`${plan.to} pin `)));
  return [h('div', { class: 'pad' }, h('div', { class: 'from-to' }, pickPart('planFrom', 'From part'), h('span', { class: 'dim' }, 'to'), pickPart('planTo', 'To part'), button('Plan', A.makePlan))),
    plan ? plan.rows.map((p) => {
      const n = p.suggested.length;
      const done = measured(p.pin);
      const first = p.suggested.slice(0, 3).map((q, k) => `${q} (${Math.round(100 * p.sure[k])}%)`).join(', ');
      return row({ key: `plan:${p.pin}`, icon: done ? 'ok' : 'pin', colour: done ? 'var(--c-ok)' : undefined, text: nice(`${plan.from} pin ${p.pin}`), dim: done ? 'measured' : n > 4 ? `unclear: ${n} pins, try all` : n ? `try pin ${first}` : 'no idea, try all',
        title: 'Start a reading at this pin', click: () => A.startReading({ side: p.side, x: p.x, y: p.y, label: `${plan.from} pin ${p.pin}` },
          n > 4 ? [] : S.pins.filter((q) => q.ref === plan.to && p.suggested.includes(q.pad)).map((q) => ({ side: q.side, x: q.x, y: q.y }))) });
    }) : note('Says for each pin of one part which pins of the other to try first, going by the picture.')];
}
const readingsView = () => [
  section('new', 'New reading', newReading),
  section('plan', 'Plan', planView),
  section('readings', 'Readings', () => (S.probes.length ? [...S.probes].reverse().map(readingRow) : note('None yet.')), { count: S.probes.length || undefined }),
];

// ------------------------------------------------------------------ side bar: measuring

const JUDGED = { good: ['ok', 'var(--c-ok)'], off: ['warning', 'var(--c-warn)'], '': ['check', undefined] };
function measuredRow(r) {
  const [name, colour] = r.value === '' ? ['open', undefined] : JUDGED[Me.verdict(r)];
  const what = Me.WHAT[r.what];
  return row({ key: `measured:${r.id}`, icon: name, colour, text: nice(r.label), dim: r.value === '' ? what.title : `${what.title}${r.expected ? `, ${Me.showExpected(r)} expected` : ''}`, hint: Me.show(r.value, r.what), on: r.id === A.current()?.id,
    title: [r.note, r.ref_label && `Black lead on ${nice(r.ref_label)}`, r.time].filter(Boolean).join('. '), click: () => A.showStep(r.id), more: iconButton('trash', 'Delete this measurement', () => A.deleteMeasurement(r.id)) });
}
const enter = (does) => (e) => { if (e.key === 'Enter') { does(); e.preventDefault(); } };
const typed = (key, label, more = {}) => field(key, label, '', { value: S.typed[key], ...more, on: { input: (e) => { S.typed[key] = e.target.value; }, keydown: enter(more.does) }, does: undefined });
function nextView() {
  const list = S.measurements;
  const r = A.current();
  const bad = Me.shorts(list);
  const short = bad.length > 0 && h('p', { class: 'warn' }, icon('warning'), h('span', {}, `${bad.map((q) => `${nice(q.label)} reads ${Me.show(q.value, q.what)}`).join(', ')} to ground. That may be a short: look for it before you switch the power on. The supply of a fast processor can be this low by design.`));
  if (!r) {
    return h('div', { class: 'pad' }, short, list.length > 0 && h('p', {}, h('b', {}, 'Everything in the list is measured.')), button(list.length ? 'Look for More Places' : 'Make a List', A.planMeasuring, { icon: 'pulse', quiet: list.length > 0 }),
      h('p', {}, 'Lists the places worth measuring, in a safe order, with where each lead goes and what to expect. It goes by the names of your nets and pins.'));
  }
  const what = Me.WHAT[r.what];
  return h('div', { class: 'pad' }, short, h('div', { class: 'now' }, h('b', {}, what.title), h('span', { class: `power${what.power ? ' on' : ''}` }, what.power ? 'Power on' : 'Power off')), r.note && h('p', {}, r.note),
    h('ol', { class: 'how' }, Me.howTo(r, nice).map((t) => h('li', {}, t))), r.expected && h('p', {}, 'Expect ', h('b', {}, Me.showExpected(r)), '.'),
    h('label', { class: 'stack' }, `What it shows, in ${what.unit}`, h('div', { class: 'from-to' }, typed('value', `Value in ${what.unit}`, { does: A.saveValue }), button('Save', A.saveValue), button('Skip', A.skipStep, { quiet: true }))));
}
function ownView() {
  if (S.tool !== 'measure') return h('div', { class: 'pad' }, button('Measure a Point', () => A.setTool('measure'), { keys: 'E', icon: 'pulse', quiet: true }), h('p', {}, 'Click any pin, pad or spot on the board and write down what you measured there.'));
  const black = A.blackLead();
  const asks = S.wantBlack || !black;
  const what = Me.WHAT[S.typed.what];
  return h('div', { class: 'pad' }, h('ul', { class: 'leads' }, h('li', { class: 'black' }, asks ? 'Click a ground point on the board for the black lead' : [h('b', {}, nice(black.label)), ' ', h('button', { type: 'button', class: 'link', on: { click: A.moveBlack } }, 'Change')]),
    !asks && h('li', { class: 'red' }, S.point ? h('b', {}, nice(S.point.label)) : 'Click where the red lead goes')),
  S.point && !asks && [h('select', { class: 'field', 'aria-label': 'What you measure', 'data-key': 'what', on: { change: (e) => { S.typed.what = e.target.value; changed(); } } }, Object.entries(Me.WHAT).map(([id, w]) => h('option', { value: id, selected: id === S.typed.what }, `${w.title} (${w.unit})`))),
    h('label', { class: 'stack' }, `What it shows, in ${what.unit}. Leave empty to do it later`, typed('own', `Value in ${what.unit}`, { does: A.savePoint })),
    h('label', { class: 'stack' }, 'What you expect, if you know: 3.3, or >5', typed('expected', 'What you expect', { does: A.savePoint })), h('label', { class: 'stack' }, 'Note', typed('note', 'Note', { does: A.savePoint, maxlength: '300' }))],
  h('div', { class: 'buttons' }, S.point && !asks && button('Save', A.savePoint), button('Stop', () => { S.point = null; A.setTool('select'); }, { quiet: true, keys: 'Esc' })));
}
function measureView() {
  const list = S.measurements;
  const done = list.filter((r) => r.value !== '').length;
  return [
    section('next', 'Next', nextView, { count: list.length ? `${done} of ${list.length}` : undefined }),
    section('own', 'A point of your own', ownView),
    section('places', 'Places', () => (list.length ? list.map(measuredRow) : note('None yet.'))),
  ];
}

// ------------------------------------------------------------------ side bar: traces

const sure = (v) => `${Math.round(100 * v)}%`;
const WHY = { near: 'very close, but a gap may show', print: 'hidden by printed text', touch: 'touches', end: 'ends here', edge: 'between two photos', measured: 'measured' };
function traceView() {
  const t = S.trace;
  const pin = (label) => S.pins.find((p) => M.pinLabel(p) === label);
  const goLabel = (label) => {
    const p = pin(label) || M.find(label.replace(/ (end \d|\(.*)$/, ''), { items: S.items, pins: S.pins, parts: [], width: 0, height: 0 })[0];
    if (p) A.goTo({ side: p.side, x: p.x, y: p.y });
  };
  return [
    h('div', { class: 'pad' }, S.tool === 'trace' ? h('p', {}, 'Click a piece of copper on the board.') : button('Follow a Trace', () => A.setTool('trace'), { keys: 'W', icon: 'route' })),
    row({ key: 'vias', text: 'Go through vias', checked: get('trace.vias'), click: () => A.flip('trace.vias') }),
    row({ key: 'copper', text: 'Show the copper picture', checked: get('board.copper'), hint: 'C', click: () => A.flip('board.copper') }),
    t && section('traced', 'This trace', () => [
      t.old && h('div', { class: 'pad' }, h('p', {}, 'You changed something since this trace was followed.'), button('Follow It Again', () => A.follow(t.from.x, t.from.y, t.from.side), { quiet: true, icon: 'reload' })),
      note(`${t.pieces} piece${t.pieces === 1 ? '' : 's'} of copper, through ${t.vias} via${t.vias === 1 ? '' : 's'}.${t.nets.length ? ` Known net: ${t.nets.join(' and ')}.` : ''}`),
      t.pads.length ? t.pads.map((p) => row({ key: `pad:${p}`, icon: 'pin', text: nice(p), hint: sure(t.sure[p]), title: 'How sure the picture makes this connection', click: () => goLabel(p) })) : note('It reaches no pin, pad or part.'),
      t.weakest && row({ key: 'weakest', icon: 'warning', tone: 'warning', text: 'Weakest place', dim: `${WHY[t.weakest.kind] || t.weakest.kind}, ${sure(t.weakest.sure)}`, click: () => A.goTo(t.weakest) }),
      t.loose.map((e, k) => row({ key: `loose:${k}`, icon: 'info', text: 'Ends in nothing', dim: `${mm(e.x)}, ${mm(e.y)} ${e.side}`, click: () => A.goTo(e) })),
      note('What the picture suggests, not a measurement.'),
    ], { tools: iconButton('close', 'Clear the trace', A.clearTrace) }),
    section('check', 'Check', () => h('div', { class: 'pad' }, button('Check Everything', A.checkAll, { icon: 'ok', quiet: !!t }), h('p', {}, S.checked ? `${{ passed: 'The self-check passed: the nets you named fit.', incomplete: 'The self-check is incomplete: no two known nets are joined, but some of their connections were not found.', failed: 'The self-check failed: do not trust the net list yet.' }[S.checked.verdict] || 'No self-check yet: name two nets you know.'}${S.stale ? ' You changed something since: check again.' : ''}` : 'Compares the traces with the nets you know and with your readings, and lists what is worth a look.'), S.checked && h('p', {}, M.agreement(S.checked.readings)))),
  ];
}

export const PLACES = {
  board: { title: 'Board', icon: 'board', view: boardView },
  search: { title: 'Search', icon: 'search', view: searchView },
  readings: { title: 'Readings', icon: 'meter', view: readingsView },
  measure: { title: 'Measure', icon: 'pulse', view: measureView },
  traces: { title: 'Traces', icon: 'route', view: traceView },
};
export const sideBar = () => [h('h2', { class: 'side-title' }, PLACES[S.place].title), S.busy && h('div', { class: 'busy', role: 'progressbar', 'aria-label': S.busy }), h('div', { class: 'scroll', 'data-scroll': `side:${S.place}` }, PLACES[S.place].view())];

// ------------------------------------------------------------------ the second side bar: details

const facts = (list) => h('dl', { class: 'facts' }, list.filter(([, v]) => v).map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]));
const block = (p) => `c${Math.floor(p.x / S.board.step)} r${Math.floor(p.y / S.board.step)}`;
function readingsAt(label) {
  const list = S.probes.filter((p) => p.a_label === label || p.b_label === label);
  const measured = S.measurements.filter((r) => r.label === label);
  return [measured.length > 0 && section('measured', 'Measured here', () => measured.map(measuredRow), { count: measured.length }),
    list.length > 0 && section('at', 'Readings here', () => list.map(readingRow), { count: list.length })];
}
function renaming(i) {
  const r = S.renaming;
  if (r?.id !== i.id) return h('b', {}, i.label);
  return h('input', { class: 'field', type: 'text', 'data-key': 'name', 'aria-label': 'Name', value: r.text, maxlength: '20', spellcheck: 'false', on: {
    input: (e) => { r.text = e.target.value; },
    keydown: (e) => {
      if (e.key === 'Enter') A.rename(r.text);
      else if (e.key === 'Escape') { S.renaming = null; changed(); } else return;
      e.stopPropagation();
    } } });
}
export function details() {
  const i = item(S.picked);
  const body = [];
  if (i) {
    const other = i.kind === 'via' && S.items.find((q) => q.kind === 'via' && !q.removed && q.side !== i.side && Math.hypot(q.x - i.x, q.y - i.y) < 0.7);
    const end = M.endpoint({ side: i.side, x: i.x, y: i.y, pins: [], items: [i], slack: 0.1 });
    body.push(h('div', { class: 'head' }, h('span', { style: { color: M.KIND[i.kind].colour } }, icon(i.kind, 20)), renaming(i), h('span', { class: 'dim' }, M.KIND[i.kind].one, i.removed ? ', removed' : '')),
      facts([['Number', i.label !== i.id && i.id], ['Side', i.side], ['Position', `${mm(i.x)}, ${mm(i.y)} mm`], ['Size', `${mm(i.w)} \u00d7 ${mm(i.h)} mm`], ['Block', block(i)], ['Found by', i.by === 'hand' ? 'you' : i.changed ? 'the detector, changed by you' : 'the detector'],
        ['Note', i.note], ['Other side', other && h('button', { type: 'button', class: 'link', on: { click: () => A.goTo(other) } }, other.label)]]),
      i.removed ? h('div', { class: 'pad' }, button('Bring It Back', () => A.restoreItem(i))) : [
        i.kind !== 'via' && row({ key: 'to:name', icon: 'pen', text: 'Rename', hint: 'F2', title: 'Give it the name printed on the board', click: () => run('edit.name') }),
        M.KINDS.filter((k) => k !== i.kind).map((k) => row({ key: `to:${k}`, icon: k, colour: M.KIND[k].colour, text: `Change to a ${M.KIND[k].one}`, click: () => A.changeKind(k, i) })),
        i.kind !== 'part' && row({ key: 'to:reading', icon: 'meter', text: 'Start a reading here', click: () => A.startReading(end) }),
        i.kind !== 'part' && row({ key: 'to:measure', icon: 'pulse', text: 'Measure here', click: () => A.measureHere(end) }),
        row({ key: 'to:trace', icon: 'route', text: 'Follow the trace here', click: () => A.follow(i.x, i.y, i.side) }),
        row({ key: 'to:remove', icon: 'trash', text: 'Remove', hint: 'Del', click: () => A.removeItem(i) })],
      readingsAt(end.label));
  } else if (S.pin) {
    const p = S.pin;
    body.push(h('div', { class: 'head' }, h('span', {}, icon('pin', 20)), h('b', {}, M.pinLabel(p)), h('span', { class: 'dim' }, 'pin')),
      facts([['Name', p.name], ['Net', p.net], ['Side', p.side], ['Position', `${mm(p.x)}, ${mm(p.y)} mm`], ['Block', block(p)]]),
      row({ key: 'to:reading', icon: 'meter', text: 'Start a reading here', click: () => A.startReading({ side: S.side, x: p.x, y: p.y, label: M.pinLabel(p) }) }),
      row({ key: 'to:measure', icon: 'pulse', text: 'Measure here', click: () => A.measureHere({ side: S.side, x: p.x, y: p.y, label: M.pinLabel(p) }) }),
      row({ key: 'to:trace', icon: 'route', text: 'Follow the trace here', click: () => A.follow(p.x, p.y, S.side) }), readingsAt(M.pinLabel(p)));
  } else body.push(note('Pick an item or a chip pin on the board to see what it is and what you can do with it.'));
  return [h('h2', { class: 'side-title' }, 'Details'), h('div', { class: 'scroll', 'data-scroll': 'details' }, body)];
}

// ------------------------------------------------------------------ the panel

function problemsList() {
  const list = problems();
  if (!list.length) return note(S.checked ? 'Nothing to look at.' : 'Nothing found in the lists. Use Traces: Check Everything to look at the traces as well.');
  return list.map((p, k) => row({ key: `problem:${k}`, icon: p.kind, tone: p.kind, text: p.text, dim: p.side && p.x !== null && p.x !== undefined ? `${p.side} ${mm(p.x)}, ${mm(p.y)}` : '', title: p.text, click: () => { if (p.x !== null && p.x !== undefined) A.goTo(p); } }));
}
function readingsTable() {
  if (!S.probes.length) return note('No readings yet.');
  return h('table', { class: 'table' }, h('thead', {}, h('tr', {}, ['', 'From', 'To', 'Result', 'Ohms', 'When', ''].map((t) => h('th', { scope: 'col' }, t)))),
    h('tbody', {}, [...S.probes].reverse().map((p) => h('tr', {}, h('td', {}, p.id), h('td', {}, h('button', { type: 'button', class: 'link', on: { click: () => A.goTo({ side: p.a_side, x: +p.a_x_mm, y: +p.a_y_mm }) } }, nice(p.a_label))),
      h('td', {}, h('button', { type: 'button', class: 'link', on: { click: () => A.goTo({ side: p.b_side, x: +p.b_x_mm, y: +p.b_y_mm }) } }, nice(p.b_label))), h('td', { class: beeps(p) ? 'good' : 'bad' }, beeps(p) ? 'connected' : 'not connected'), h('td', {}, p.ohms), h('td', { class: 'dim' }, p.time),
      h('td', {}, iconButton('trash', 'Delete this reading', () => A.deleteReading(p.id)))))));
}
function measuredTable() {
  if (!S.measurements.length) return note('Nothing measured yet. Measure, then Make a List.');
  const tone = { good: 'good', off: 'bad', '': '' };
  return h('table', { class: 'table' }, h('thead', {}, h('tr', {}, ['', 'What', 'Red lead', 'Black lead', 'Value', 'Expected', 'Note', 'When', ''].map((t) => h('th', { scope: 'col' }, t)))),
    h('tbody', {}, S.measurements.map((r) => h('tr', {}, h('td', {}, r.id), h('td', {}, Me.WHAT[r.what].title), h('td', {}, h('button', { type: 'button', class: 'link', on: { click: () => A.showStep(r.id) } }, nice(r.label))), h('td', {}, nice(r.ref_label)),
      h('td', { class: tone[Me.verdict(r)] }, r.value === '' ? h('span', { class: 'dim' }, 'to do') : Me.show(r.value, r.what)), h('td', {}, Me.showExpected(r)), h('td', { class: 'wide' }, r.note), h('td', { class: 'dim' }, r.time), h('td', {}, iconButton('trash', 'Delete this measurement', () => A.deleteMeasurement(r.id)))))));
}
export const PANELS = { problems: ['Problems', problemsList], readings: ['Readings', readingsTable], measured: ['Measurements', measuredTable], output: ['Output', () => h('pre', { class: 'output' }, S.log.join('\n'))] };
export function panel() {
  const count = { problems: problems().length, readings: S.probes.length, measured: S.measurements.length };
  return [h('div', { class: 'panel-h' }, h('div', { class: 'panel-tabs', role: 'tablist' }, Object.entries(PANELS).map(([id, [title]]) => h('button', { type: 'button', role: 'tab', class: `panel-tab${S.panel === id ? ' on' : ''}`, 'aria-selected': String(S.panel === id), 'data-key': `panel:${id}`, on: { click: () => { S.panel = id; changed(); } } }, title, count[id] > 0 && h('span', { class: 'badge' }, String(count[id]))))),
    h('span', { class: 'grow' }), S.panel === 'problems' && tool('trace.check', 'reload'), iconButton('close', 'Close the panel (Ctrl+J)', () => A.toggle('panel'))),
  h('div', { class: 'scroll', 'data-scroll': `panel:${S.panel}`, role: 'tabpanel' }, PANELS[S.panel][1]())];
}

// ------------------------------------------------------------------ pages

const keysOf = (keys) => keys.map((k, n) => [n > 0 && h('span', { class: 'dim' }, ' or '), k.split(' ').map((c, m) => [m > 0 && ' ', c.split(/\+(?=.)/).map((q, j) => [j > 0 && '+', h('kbd', {}, q)])])]);
function copy(text) {
  navigator.clipboard.writeText(text).then(() => toast('info', 'Copied. Paste it in a terminal in your project folder.'), () => toast('warning', 'The browser did not allow copying. Select the command and copy it by hand.'));
}
function welcome() {
  const next = S.steps.findIndex((s) => !s.done);
  const start = [['go.top', 'side'], ['go.bottom', 'side'], ['go.to', 'target'], ['view.commands', 'keys'], ['help.keys', 'keys'], ['file.settings', 'gear']];
  return h('div', { class: 'welcome' }, h('h1', {}, S.board.name), h('p', { class: 'lead' }, `A board of ${S.board.width} \u00d7 ${S.board.height} mm, from photos`),
    h('div', { class: 'two' }, h('section', {}, h('h2', {}, 'Start'), start.map(([id, name]) => h('button', { type: 'button', class: 'start', 'data-key': `start:${id}`, on: { click: () => run(id) } }, icon(name), h('span', {}, shortTitle(command(id)).replace(/\.\.\.$/, '')), command(id).keys[0] && h('kbd', {}, command(id).keys[0])))),
      h('section', {}, h('h2', {}, 'From photos to a KiCad board'), h('ol', { class: 'steps' }, S.steps.map((s, k) => h('li', { class: s.done ? 'done' : k === next ? 'next' : '' }, h('span', { class: 'step-mark' }, s.done ? icon('ok') : icon(k === next ? 'right' : 'open')),
        h('div', {}, h('b', {}, s.title), s.detail && h('span', { class: 'dim' }, ` ${s.detail}`), k === next && s.command && h('div', { class: 'command' }, h('code', {}, s.command), iconButton('copy', 'Copy the command', () => copy(s.command))),
          k === next && !s.command && (S.maps.top || S.maps.bottom) && h('div', { class: 'command-open' }, button('Open the Board', () => A.setSide(S.side))))))),
      h('p', { class: 'dim' }, 'Done something in a terminal? ', h('button', { type: 'button', class: 'link', on: { click: () => run('file.reload') } }, 'Read the lists again'), '.'))));
}
function settingsPage() {
  const word = S.words.settings.trim().toLowerCase();
  const list = SETTINGS.filter((s) => !word || `${s.group} ${s.title} ${s.about}`.toLowerCase().includes(word));
  const groups = [...new Set(list.map((s) => s.group))];
  const control = (s) => {
    const change = (v) => { if (!set(s.key, v)) toast('warning', `${s.title} should be from ${s.from} to ${s.to}.`); changed(); };
    if (s.options) return h('select', { class: 'field', 'data-key': `set:${s.key}`, 'aria-label': s.title, on: { change: (e) => change(e.target.value) } }, s.options.map((v) => h('option', { value: v, selected: v === get(s.key) }, v)));
    if (typeof s.first === 'number') return h('input', { class: 'field number', type: 'number', step: '0.1', min: String(s.from), max: String(s.to), 'data-key': `set:${s.key}`, 'aria-label': s.title, value: get(s.key), on: { change: (e) => change(+e.target.value) } });
    return null;
  };
  return h('div', { class: 'settings' }, field('settings', 'Search settings', 'Search settings', { value: S.words.settings, on: { input: (e) => { S.words.settings = e.target.value; changed(); } } }),
    h('div', { class: 'settings-body' }, h('nav', { 'aria-label': 'Groups' }, groups.map((g) => h('button', { type: 'button', class: 'start', on: { click: (e) => e.target.closest('.settings').querySelector(`[data-group="${g}"]`).scrollIntoView({ block: 'start' }) } }, g))),
      h('div', { class: 'scroll', 'data-scroll': 'settings' }, groups.length ? groups.map((g) => h('section', { 'data-group': g }, h('h2', {}, g), list.filter((s) => s.group === g).map((s) => {
        const yes = typeof s.first === 'boolean';
        return h('div', { class: `setting${isChanged(s.key) ? ' changed' : ''}` }, h('h3', {}, h('span', { class: 'dim' }, `${s.group}: `), s.title),
          yes ? h('label', { class: 'tick-row' }, h('input', { type: 'checkbox', 'data-key': `set:${s.key}`, checked: get(s.key), on: { change: () => A.flip(s.key) } }), h('span', { class: `tick${get(s.key) ? ' on' : ''}` }, icon('check', 12)), s.about) : [h('p', {}, s.about), control(s)]);
      }))) : note('No setting with that word.'))));
}
function keysPage() {
  const word = S.words.keys;
  const all = COMMANDS.filter((c) => !c.hidden);
  const list = M.rank(word, all, (c) => `${c.title} ${c.keys.join(' ')}`).map((r) => r.item);
  if (!word.trim()) list.sort((a, b) => !a.keys.length - !b.keys.length);
  return h('div', { class: 'settings' }, field('keys', 'Search commands and keys', 'Type to search in keybindings', { value: word, on: { input: (e) => { S.words.keys = e.target.value; changed(); } } }),
    h('div', { class: 'scroll', 'data-scroll': 'keys' }, h('table', { class: 'table' }, h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Command'), h('th', { scope: 'col' }, 'Keybinding'))),
      h('tbody', {}, list.map((c) => h('tr', {}, h('td', {}, h('button', { type: 'button', class: 'link plain', disabled: !can(c), on: { click: () => run(c.id) } }, c.title)), h('td', {}, keysOf(c.keys))))))));
}
export const PAGE_VIEWS = { welcome, settings: settingsPage, keys: keysPage };

/** What VS Code shows when nothing is open: a few keys. */
export const empty = () => h('div', { class: 'empty' }, ['view.commands', 'go.to', 'go.top', 'go.bottom', 'file.settings'].map((id) => h('button', { type: 'button', on: { click: () => run(id) } }, h('span', {}, shortTitle(command(id)).replace(/\.\.\.$/, '')), h('span', {}, keysOf(command(id).keys.slice(0, 1))))));

export function noMap() {
  return h('div', { class: 'no-map' }, h('p', {}, `There is no map of the ${S.side} side yet.`), button('See the Steps', () => A.openTab('welcome')));
}
