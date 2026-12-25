// Puts the page together, and starts it.
import * as A from './actions.js';
import * as B from './board.js';
import { COMMANDS, can, command, press, run, shortTitle, ui } from './commands.js';
import { fill, h, icon, marked } from './dom.js';
import * as M from './model.js';
import { closeMenu, iconButton, menuBar, openMenu, tool } from './parts.js';
import { S, ask, changed, closeToast, gone, item, listen, log, problems, reload, saveAll, take, unsaved } from './state.js';
import * as V from './views.js';

const SIZES = 'board-editor.sizes';
let sizes = { side: 270, details: 260, panel: 200 };
try { sizes = { ...sizes, ...JSON.parse(localStorage.getItem(SIZES) || '{}') }; } catch { /* the usual sizes */ }

// ------------------------------------------------------------------ the frame: made once, filled again after a change

const el = {
  title: h('header', { class: 'title-row' }), bar: h('nav', { class: 'icon-bar', 'aria-label': 'Views' }), side: h('aside', { class: 'side-bar', 'aria-label': 'Side bar' }),
  tabs: h('div', { class: 'tab-row' }), path: h('div', { class: 'path-bar' }), page: h('div', { class: 'page' }), view: h('div', { class: 'view' }, B.canvas), none: h('div', {}),
  panel: h('section', { class: 'panel', 'aria-label': 'Panel' }), details: h('aside', { class: 'side-bar details', 'aria-label': 'Details' }), status: h('footer', { class: 'status-bar' }), toasts: h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' }),
  where: h('span', { class: 'status-item', title: 'Position in mm' }), zoom: h('button', { type: 'button', class: 'status-item', title: 'Fit the board (F)', on: { click: A.fit } }),
};

/** An edge that can be dragged to make a side bar or the panel wider. */
function edge(name, way, low, high) {
  const flat = way === 'up';
  return h('div', { class: `edge ${way}`, role: 'separator', 'aria-orientation': flat ? 'horizontal' : 'vertical', on: {
    pointerdown: (e) => {
      const from = flat ? e.clientY : e.clientX;
      const was = sizes[name];
      const sign = way === 'right' ? 1 : -1;
      const move = (q) => { sizes[name] = Math.round(Math.max(low, Math.min(high(), was + sign * ((flat ? q.clientY : q.clientX) - from)))); place(); };
      const end = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', end); document.body.classList.remove('resizing'); try { localStorage.setItem(SIZES, JSON.stringify(sizes)); } catch { /* not kept */ } };
      addEventListener('pointermove', move);
      addEventListener('pointerup', end);
      document.body.classList.add('resizing');
      e.preventDefault();
    } } });
}
const edges = { side: edge('side', 'right', 170, () => innerWidth * 0.5), details: edge('details', 'left', 170, () => innerWidth * 0.5), panel: edge('panel', 'up', 90, () => innerHeight * 0.7) };

function place() {
  const app = document.getElementById('app');
  app.style.setProperty('--side', `${sizes.side}px`);
  app.style.setProperty('--details', `${sizes.details}px`);
  app.style.setProperty('--panel', `${sizes.panel}px`);
}

function build() {
  fill(el.title, h('div', { class: 'title-start' }, h('span', { class: 'mark' }, h('img', { src: '/editor/icon.svg', width: 16, height: 16, alt: '' })), h('span', { class: 'narrow-only' }, iconButton('menu', 'All commands', () => run('view.commands'))), menuBar()),
    h('button', { type: 'button', class: 'search-field', title: 'Go to an item, pin or position (Ctrl+P)', on: { click: () => run('go.to') } }, icon('search'), h('span', {}, S.board.name)),
    h('div', { class: 'title-end' }));
  document.getElementById('app').replaceChildren(el.title, h('div', { class: 'frame-body' }, el.bar, el.side, h('main', { class: 'middle' }, h('div', { class: 'main' }, el.tabs, el.path, h('div', { class: 'stage' }, el.view, el.none, el.page)), el.panel), el.details), el.status);
  document.body.append(el.toasts);
  place();
  new ResizeObserver(B.resize).observe(el.view);
  // a new screen with another pixel size, or the window moved to one
  matchMedia(`(resolution: ${devicePixelRatio}dppx)`).addEventListener('change', B.resize);
}

const SAVED = { loading: ['busy', 'Loading'], saving: ['busy', 'Saving...'], saved: ['ok', 'Saved'], failed: ['error', 'Not saved'], clean: ['ok', 'Nothing to save'] };
let closed = '';

function render() {
  if (!S.ready) return;
  const list = problems();
  const n = (k) => list.filter((p) => p.kind === k).length;
  document.title = `${unsaved() ? '\u25cf ' : ''}${S.board.name} - Board editor`;
  fill(el.title.lastChild, tool('view.side', S.open.side ? 'leftOn' : 'left'), tool('view.panel', S.open.panel ? 'panelOn' : 'panel'), tool('view.details', S.open.details ? 'secondOn' : 'second'));

  fill(el.bar, Object.entries(V.PLACES).map(([id, p]) => {
    const count = id === 'traces' ? n('error') + n('warning') : 0;
    return h('button', { type: 'button', class: `icon-item${S.open.side && S.place === id ? ' on' : ''}`, title: p.title, 'aria-label': p.title, 'data-key': `place:${id}`, 'aria-pressed': String(S.open.side && S.place === id), on: { click: () => A.openPlace(id) } }, icon(p.icon, 20), count > 0 && h('span', { class: 'count' }, String(count)));
  }), h('span', { class: 'grow' }), h('button', { type: 'button', class: 'icon-item', title: 'Manage', 'aria-label': 'Manage', 'data-key': 'manage', 'aria-haspopup': 'true', on: { click: (e) => { const r = e.currentTarget.getBoundingClientRect(); openMenu(['view.commands', '', 'file.settings', 'help.keys', '', 'look.system', 'look.dark', 'look.light', '', 'help.welcome', 'help.docs'], r.right + 4, r.bottom, { from: { height: 0 } }); } } }, icon('gear', 20)));

  const shut = [S.open.side ? '' : 's', S.open.panel ? '' : 'p', S.open.details ? '' : 'd'].join('');
  if (shut !== closed) {
    document.getElementById('app').dataset.shut = shut;
    closed = shut;
  }
  el.side.hidden = !S.open.side;
  el.details.hidden = !S.open.details;
  el.panel.hidden = !S.open.panel;
  if (S.open.side) fill(el.side, V.sideBar(), edges.side);
  if (S.open.details) fill(el.details, V.details(), edges.details);
  if (S.open.panel) fill(el.panel, V.panel(), edges.panel);

  // tabs, the path below them, and what is open
  const board = A.isSide(S.tab);
  const name = (t) => (A.isSide(t) ? (t === 'top' ? 'Top side' : 'Bottom side') : A.PAGES[t]);
  const picture = { welcome: 'home', settings: 'gear', keys: 'keys' };
  fill(el.tabs, h('div', { class: 'tabs', role: 'tablist' }, S.tabs.map((t) => h('div', { class: `tab${t === S.tab ? ' on' : ''}`, on: { auxclick: (e) => { if (e.button === 1) A.closeTab(t); } } },
    h('button', { type: 'button', role: 'tab', class: 'tab-main', 'aria-selected': String(t === S.tab), 'data-key': `tab:${t}`, on: { click: () => A.openTab(t) } }, icon(picture[t] || 'side'), name(t)), iconButton('close', `Close ${name(t)}`, () => A.closeTab(t), { class: 'icon-button tab-close' })))),
  board && h('div', { class: 'tab-tools', role: 'toolbar', 'aria-label': 'Tools' }, Object.keys(A.TOOLS).map((t) => tool(`tool.${t}`)), h('span', { class: 'line' }), tool('edit.undo', 'undo'), tool('edit.redo', 'redo'), tool('view.fit', 'fit')));
  const i = item(S.picked);
  const crumbs = board ? [S.board.name, name(S.side), i ? `Block c${Math.floor(i.x / S.board.step)} r${Math.floor(i.y / S.board.step)}` : '', i?.label || (S.pin ? M.pinLabel(S.pin) : '')].filter(Boolean) : [];
  el.path.hidden = !board;
  fill(el.path, crumbs.map((c, k) => [k > 0 && icon('right', 12), h('span', {}, c)]), h('span', { class: 'grow' }), S.side === 'bottom' && h('span', { class: 'dim', title: 'So that both sides line up' }, 'shown mirrored'));

  el.view.hidden = !board;
  el.page.hidden = board;
  const missing = board && !S.maps[S.side];
  el.none.hidden = !missing;
  fill(el.none, missing && V.noMap());
  fill(el.page, !board && (S.tab ? V.PAGE_VIEWS[S.tab]() : V.empty()));
  if (board) { B.cursor(); B.draw(); }
  if (S.cursor) ui.focus(S.cursor);
  S.cursor = '';

  // the status bar
  const [mark, word] = SAVED[S.saved];
  const status = (props, ...kids) => h(props.on ? 'button' : 'span', { ...(props.on ? { type: 'button' } : {}), class: `status-item${props.tone ? ` tone-${props.tone}` : ''}`, title: props.title, 'data-key': props.key, on: props.on }, ...kids);
  fill(el.status, status({ title: S.savedAt ? `Saved to data/ at ${S.savedAt}` : 'Every change is saved straight away', tone: S.saved === 'failed' ? 'error' : undefined, key: 'saved', on: S.saved === 'failed' ? { click: saveAll } : { click: () => A.openPanel('output') } }, icon(mark), word),
    status({ title: 'Problems', key: 'problems', on: { click: () => A.openPanel('problems') } }, icon('error'), String(n('error')), icon('warning'), String(n('warning')), icon('info'), String(n('info'))),
    S.busy ? status({}, icon('busy'), S.busy) : S.chord ? status({}, S.chord) : board && S.tool !== 'select' && status({}, A.TOOLS[S.tool].about),
    h('span', { class: 'grow' }), board && [el.where, el.zoom, status({ title: 'Show the other side (X)', key: 'side', on: { click: () => run('go.other') } }, icon('side'), S.side === 'top' ? 'Top' : 'Bottom')]);
  zoomText();

  fill(el.toasts, S.toasts.map((t) => h('div', { class: `toast tone-${t.kind}` }, icon(t.kind), h('p', {}, t.text), iconButton('close', 'Close', () => closeToast(t.id)),
    t.does && h('div', { class: 'toast-do' }, h('button', { type: 'button', class: 'button', on: { click: () => { closeToast(t.id); t.does.run(); } } }, t.does.text)))));
}
const zoomText = () => { if (S.view) el.zoom.textContent = `${S.view.s >= 10 ? Math.round(S.view.s) : S.view.s.toFixed(1)} px/mm`; };

B.hooks.pointer = (x, y, near) => {
  el.where.textContent = x === null ? '' : `${near ? `${near}   ` : ''}x ${x.toFixed(2)}  y ${y.toFixed(2)}   c${Math.floor(x / S.board.step)} r${Math.floor(y / S.board.step)}`;
};
B.hooks.zoom = zoomText;
B.hooks.menu = (px, py, x, y) => {
  const list = S.items.filter((i) => !i.removed || i.id === S.picked);
  const i = M.hit(list, S.side, x, y, Math.max(0.25, 6 / S.view.s));
  if (i) A.pick(i.id);
  openMenu([...(i ? [...V.itemMenu(i), ''] : [{ text: 'Follow the Trace Here', run: () => A.follow(x, y) }, ...['via', 'testpad'].map((k) => ({ text: `Add a ${M.KIND[k].one.replace(/\b\w/g, (c) => c.toUpperCase())} Here`, run: () => { S.tool = k; A.clickAt(x, y); S.tool = 'select'; } })), '']), 'go.other', 'view.fit', '', 'set.board.numbers', 'set.board.copper'], px, py);
};

// ------------------------------------------------------------------ the pick list: commands with > in front, else places

ui.pick = (start) => {
  closeMenu();
  document.querySelector('.pick')?.remove();
  const back = document.activeElement;
  let at = 0;
  let rows = [];
  const list = h('div', { class: 'pick-list', role: 'listbox', id: 'pick-list' });
  const input = h('input', { type: 'text', class: 'field', value: start, placeholder: 'An item, a pin, or a position such as 12.5, 8. Type > for commands.', 'aria-label': 'Go to, or > for commands', role: 'combobox', 'aria-expanded': 'true', 'aria-controls': 'pick-list', spellcheck: 'false' });
  const dialog = h('div', { class: 'pick', role: 'dialog', 'aria-label': 'Pick' }, input, list);
  const close = () => { dialog.remove(); document.removeEventListener('pointerdown', away, true); back?.focus?.({ preventScroll: true }); };
  const away = (e) => { if (!dialog.contains(e.target)) close(); };
  const go = (r) => { close(); r.run(); changed(); };
  const show = () => {
    const q = input.value;
    if (q.startsWith('>')) {
      rows = M.rank(q.slice(1).trim(), COMMANDS.filter((c) => !c.hidden && can(c)), (c) => c.title).map(({ item: c, marks }) => ({ text: marked(c.title, marks), hint: c.keys[0], run: () => run(c.id) }));
    } else {
      rows = M.find(q, { items: S.items, pins: S.pins, parts: S.parts, width: S.board.width, height: S.board.height }).slice(0, 60).map((r) => ({ icon: r.icon, colour: M.KIND[r.icon]?.colour, text: r.label, dim: [r.detail, r.side].filter(Boolean).join(', '), run: () => A.goTo(r) }));
      if (!q.trim()) rows = ['go.top', 'go.bottom', 'view.commands'].map((id) => ({ text: shortTitle(command(id)), hint: command(id).keys[0], run: () => run(id) }));
    }
    at = 0;
    paint();
  };
  const paint = () => {
    list.replaceChildren(...(rows.length ? rows.map((r, k) => h('div', { class: `pick-row${k === at ? ' on' : ''}`, role: 'option', id: `pick-${k}`, 'aria-selected': String(k === at), on: { click: () => go(r) } }, r.icon && h('span', { class: 'row-icon', style: r.colour ? { color: r.colour } : {} }, icon(r.icon)), h('span', { class: 'row-text' }, r.text), r.dim && h('span', { class: 'dim row-dim' }, r.dim), r.hint && h('span', { class: 'row-hint' }, r.hint))) : [h('p', { class: 'note' }, 'Nothing found.')]));
    input.setAttribute('aria-activedescendant', rows.length ? `pick-${at}` : '');
    list.children[at]?.scrollIntoView({ block: 'nearest' });
  };
  input.addEventListener('input', show);
  input.addEventListener('keydown', (e) => {
    const by = { ArrowDown: 1, ArrowUp: -1, PageDown: 10, PageUp: -10 }[e.key];
    if (by && rows.length) { at = Math.abs(by) === 1 ? (at + by + rows.length) % rows.length : Math.max(0, Math.min(rows.length - 1, at + by)); paint(); } else if (e.key === 'Enter' && rows[at]) go(rows[at]);
    else if (e.key === 'Escape') close();
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
  document.body.append(dialog);
  setTimeout(() => document.addEventListener('pointerdown', away, true));
  show();
  input.focus();
  input.setSelectionRange(start.length, start.length);
};
ui.focus = (key) => setTimeout(() => { const e = document.querySelector(`[data-key="${key}"]`); e?.focus(); e?.select?.(); });

// ------------------------------------------------------------------ keys

document.addEventListener('keydown', (e) => {
  if (document.querySelector('.pick')?.contains(e.target)) return;
  // the arrows move through a list, as in VS Code
  if (e.target.matches?.('[data-row]') && ['ArrowDown', 'ArrowUp', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
    const all = [...e.target.closest('.scroll').querySelectorAll('[data-row]')];
    const k = all.indexOf(e.target);
    const open = e.target.getAttribute('aria-expanded');
    if (e.key === 'ArrowDown') all[k + 1]?.focus();
    else if (e.key === 'ArrowUp') all[k - 1]?.focus();
    else if ((e.key === 'ArrowRight' && open === 'false') || (e.key === 'ArrowLeft' && open === 'true')) e.target.click();
    e.preventDefault();
    return;
  }
  if (press(e, M.keyOf(e))) e.preventDefault();
});
addEventListener('focus', () => { if (S.ready) reload(true); });
addEventListener('beforeunload', (e) => { if (unsaved()) e.preventDefault(); });

// ------------------------------------------------------------------ start

async function start() {
  let d;
  try { d = await ask('/api/state'); } catch {
    fill(document.getElementById('app'), h('div', { class: 'starting' }, h('p', {}, gone), h('button', { type: 'button', class: 'button', on: { click: () => location.reload() } }, 'Try Again')));
    return;
  }
  take(d);
  S.ready = true;
  S.saved = 'clean';
  if (innerWidth < 1000) S.open.details = false;
  if (innerWidth <= 760) S.open.side = false;
  if (!d.maps.top && !d.maps.bottom || !d.auto.length) {
    S.tabs = ['welcome', ...(d.maps.top || d.maps.bottom ? S.tabs : [])];
    S.tab = 'welcome';
  }
  log(`${d.board.name}: ${d.auto.length} items found, ${d.review.length} corrections, ${d.probes.length} readings, ${d.measurements.length} measurements.`);
  if (d.left_out.length) log(`Photos that cannot be read (save them as JPG): ${d.left_out.join(', ')}`);
  build();
  listen(render);
  changed();
}
start();
