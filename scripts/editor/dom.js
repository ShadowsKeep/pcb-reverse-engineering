// Building the page. Text always goes in as text, never as HTML: names and notes come from files.
import { PATHS } from './icons.js';

export function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'on') for (const [name, f] of Object.entries(v)) e.addEventListener(name, f);
    else if (k === 'style') for (const [name, value] of Object.entries(v)) e.style.setProperty(name, value);
    else if (k === 'value' || k === 'checked' || k === 'selected') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.flat(9).filter((c) => c !== null && c !== undefined && c !== false));
  return e;
}

export function icon(name, size = 16) {
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('width', size);
  svg.setAttribute('height', size);
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(NS, 'path');
  path.setAttribute('d', PATHS[name] || PATHS.info);
  svg.append(path);
  return svg;
}

/** Text with some of its letters marked. */
export const marked = (text, marks) => {
  if (!marks?.length) return text;
  const on = new Set(marks);
  return [...text].map((c, k) => (on.has(k) ? h('b', { class: 'hit' }, c) : c));
};

/** Put new content in a place and keep what the person was doing: the focus, the cursor in a field, how far a list
    was scrolled. Elements are recognised by data-key. */
export function fill(place, ...kids) {
  const at = document.activeElement;
  const key = place.contains(at) ? at.dataset.key : null;
  const cursor = key && at.selectionStart !== undefined && at.type !== 'number' ? [at.selectionStart, at.selectionEnd] : null;
  const scrolled = [...place.querySelectorAll('[data-scroll]')].map((e) => [e.dataset.scroll, e.scrollTop]);
  place.replaceChildren(...kids.flat(9).filter((c) => c !== null && c !== undefined && c !== false));
  for (const [name, top] of scrolled) {
    const e = place.querySelector(`[data-scroll="${CSS.escape(name)}"]`);
    if (e) e.scrollTop = top;
  }
  if (!key) return;
  const e = place.querySelector(`[data-key="${CSS.escape(key)}"]`);
  if (!e) return;
  e.focus({ preventScroll: true });
  if (cursor && e.setSelectionRange) try { e.setSelectionRange(...cursor); } catch { /* not a text field */ }
}
