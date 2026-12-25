// Small pieces the views are made of: rows, sections, buttons, ticks and menus.
import { MENUS, can, command, run, shortTitle } from './commands.js';
import { fill, h, icon } from './dom.js';
import { S, changed } from './state.js';

export const iconButton = (name, title, click, more = {}) => h('button', { type: 'button', class: 'icon-button', title, 'aria-label': title, on: { click }, ...more }, icon(name));

/** A button for a command, with its key in the tip. */
export function tool(id, name) {
  const c = command(id);
  const tip = c.keys[0] ? `${shortTitle(c)} (${c.keys[0]})` : shortTitle(c);
  return iconButton(name || c.icon, tip, () => run(id), { 'data-key': `tool:${id}`, disabled: !can(c), 'aria-pressed': c.on ? String(!!c.on()) : undefined });
}

export const button = (text, click, more = {}) => h('button', { type: 'button', class: `button${more.quiet ? ' quiet' : ''}`, 'data-key': `b:${text}`, on: { click }, title: more.title, disabled: more.disabled },
  more.icon && icon(more.icon), h('span', {}, text), more.keys && h('kbd', {}, more.keys));

/** One line in a list. */
export function row({ key, icon: name, colour, text, dim, hint, on, click, depth = 0, turn, menu, more, title, tone, checked }) {
  return h('div', { class: `row${on ? ' on' : ''}${tone ? ` tone-${tone}` : ''}`, style: { '--depth': depth } },
    h('button', { type: 'button', class: 'row-main', 'data-key': key, 'data-row': true, title: title || undefined, 'aria-expanded': turn === undefined ? undefined : String(turn),
      'aria-pressed': checked === undefined ? undefined : String(!!checked),
      on: { click, contextmenu: menu ? (e) => { e.preventDefault(); menu(e); } : undefined && null } },
    turn !== undefined && h('span', { class: 'turn' }, icon(turn ? 'down' : 'right', 14)),
    checked !== undefined && h('span', { class: `tick${checked ? ' on' : ''}` }, icon('check', 12)),
    name && h('span', { class: 'row-icon', style: colour ? { color: colour } : {} }, icon(name)),
    h('span', { class: 'row-text' }, text),
    dim && h('span', { class: 'dim row-dim' }, dim),
    hint && h('span', { class: 'row-hint' }, hint)),
    more && h('span', { class: 'row-more' }, more));
}

export function section(id, title, kids, { count, tools } = {}) {
  const open = S.unfolded.has(id);
  const flip = () => { if (open) S.unfolded.delete(id); else S.unfolded.add(id); changed(); };
  return h('section', { class: 'pane' },
    h('div', { class: 'pane-h' },
      h('button', { type: 'button', class: 'pane-turn', 'data-key': `pane:${id}`, 'data-row': true, 'aria-expanded': String(open), on: { click: flip } },
        icon(open ? 'down' : 'right', 14), h('span', {}, title), count !== undefined && h('span', { class: 'badge' }, String(count))),
      open && tools),
    open && h('div', { class: 'pane-body' }, typeof kids === 'function' ? kids() : kids));
}
export const note = (...text) => h('p', { class: 'note' }, ...text);

// ------------------------------------------------------------------ menus

let shut = null;
export const closeMenu = () => { shut?.(); shut = null; };

/** A list of command ids ('' is a line, or { text, icon, run, off } for something of its own) at a place on the screen. */
export function openMenu(ids, x, y, { from = null, sideways } = {}) {
  closeMenu();
  const back = document.activeElement;
  const entries = ids.map((id) => {
    if (id === '') return h('div', { class: 'menu-rule', role: 'separator' });
    const own = typeof id === 'object';
    const c = own ? id : command(id);
    const off = own ? c.off : !can(c);
    const go = () => { closeMenu(); back?.focus?.({ preventScroll: true }); if (own) c.run(); else run(id); changed(); };
    return h('button', { type: 'button', class: 'menu-item', role: 'menuitem', 'aria-disabled': off ? 'true' : undefined, on: { click: () => { if (!off) go(); }, pointerenter: (e) => e.currentTarget.focus() } },
      h('span', { class: 'menu-check' }, !own && c.on?.() ? icon('check') : ''), h('span', { class: 'menu-text' }, own ? c.text : shortTitle(c)),
      h('span', { class: 'menu-hint' }, own ? c.hint || '' : c.keys[0] || ''));
  });
  const list = h('div', { class: 'menu-list', role: 'menu', tabindex: '-1' }, entries);
  document.body.append(list);
  const r = list.getBoundingClientRect();
  list.style.left = `${Math.max(4, Math.min(x, innerWidth - r.width - 4))}px`;
  list.style.top = `${y + r.height > innerHeight - 4 ? Math.max(4, y - r.height - (from ? from.height + 4 : 0)) : y}px`;
  const items = entries.filter((e) => e.matches('button'));
  list.addEventListener('keydown', (e) => {
    const k = items.indexOf(document.activeElement);
    const to = { ArrowDown: (k + 1) % items.length, ArrowUp: (k - 1 + items.length) % items.length, Home: 0, End: items.length - 1 }[e.key];
    if (to !== undefined) items[to].focus();
    else if (e.key === 'Escape' || e.key === 'Tab') { closeMenu(); back?.focus?.({ preventScroll: true }); } else if (sideways && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) sideways(e.key === 'ArrowLeft' ? -1 : 1);
    else if (e.key !== 'Enter' && e.key !== ' ') return;
    if (e.key !== 'Enter' && e.key !== ' ') e.preventDefault();
    e.stopPropagation();
  });
  const away = (e) => { if (!list.contains(e.target)) closeMenu(); };
  setTimeout(() => document.addEventListener('pointerdown', away, true));
  window.addEventListener('blur', closeMenu);
  shut = () => { document.removeEventListener('pointerdown', away, true); window.removeEventListener('blur', closeMenu); list.remove(); document.querySelectorAll('.menu-button.on').forEach((b) => b.classList.remove('on')); };
  (from ? items[0] : list).focus({ preventScroll: true });
}

export function menuBar() {
  const bar = h('div', { class: 'menu-bar', role: 'menubar' });
  const show = (k) => {
    const n = (k + MENUS.length) % MENUS.length;
    const b = bar.children[n];
    const r = b.getBoundingClientRect();
    openMenu(MENUS[n][1], r.left, r.bottom + 3, { from: r, sideways: (way) => show(n + way) });
    b.classList.add('on');
  };
  fill(bar, MENUS.map(([name], k) => h('button', { type: 'button', class: 'menu-button', role: 'menuitem', 'aria-haspopup': 'true', on: {
    click: (e) => (e.currentTarget.classList.contains('on') ? closeMenu() : show(k)),
    pointerenter: () => { if (document.querySelector('.menu-button.on')) show(k); },
    // the focus stays where it was, so a command from the menu lands there
    pointerdown: (e) => { e.preventDefault(); if (e.currentTarget.classList.contains('on')) e.stopPropagation(); } } }, name)));
  return bar;
}
