// The picture of the board: drawing it, and what the mouse does on it.
import * as A from './actions.js';
import * as Me from './measure.js';
import * as M from './model.js';
import { get } from './settings.js';
import { S, changed, item, nice } from './state.js';
import { h } from './dom.js';

export const canvas = h('canvas', { id: 'board', tabindex: '0', 'aria-label': 'The board. Use the lists beside it to reach items with the keyboard.' });
const ctx = canvas.getContext('2d');
const FONT = '"Segoe WPC", "Segoe UI", system-ui, sans-serif';
const GREEN = '#3ddc84';
const RED = '#ff5c5c';

const pictures = {};
function picture(kind, side) {
  const there = kind === 'map' ? S.maps[side] : S.copper[side];
  if (!there) return null;
  const key = `${kind}/${side}`;
  if (pictures[key]?.of !== S.pictures) {
    const im = new Image();
    im.onload = changed;
    im.src = `/${key}.jpg?${S.pictures}`;
    im.of = S.pictures;                             // read again after the lists were
    pictures[key] = im;
  }
  return pictures[key].complete && pictures[key].naturalWidth ? pictures[key] : null;
}

export function resize() {
  const r = canvas.getBoundingClientRect();
  if (r.width < 20 || r.height < 20) return;
  const d = window.devicePixelRatio || 1;
  canvas.width = Math.round(r.width * d);
  canvas.height = Math.round(r.height * d);
  ctx.setTransform(d, 0, 0, d, 0, 0);
  const first = !S.view || !S.size.w || S.fitted;
  if (!first) S.view = { ...S.view, x: S.view.x + (r.width - S.size.w) / 2, y: S.view.y + (r.height - S.size.h) / 2 };
  S.size = { w: r.width, h: r.height };
  if (first && S.board) S.view = M.fit(S.size, S.board);
  draw();
}

function label(text, x, y, colour) {
  ctx.lineWidth = 3;
  ctx.strokeStyle = 'rgba(0,0,0,.85)';
  ctx.strokeText(text, x, y);
  ctx.fillStyle = colour;
  ctx.fillText(text, x, y);
}

function overlay(im) {
  const { margin, map_width: wide } = S.board;
  const v = S.view;
  ctx.imageSmoothingEnabled = v.s < (im.naturalWidth / wide) * 1.5;
  ctx.drawImage(im, v.x - margin * v.s, v.y - margin * v.s, wide * v.s, ((wide * im.naturalHeight) / im.naturalWidth) * v.s);
}

export function draw() {
  if (!S.ready || !S.size.w) return;
  if (!S.view) S.view = M.fit(S.size, S.board);
  const v = S.view;
  const { width, height, step } = S.board;
  const at = (x, y) => M.toScreen(v, x, y);
  ctx.clearRect(0, 0, S.size.w, S.size.h);
  const im = (get('board.copper') && picture('copper', S.side)) || picture('map', S.side);
  if (im) overlay(im);
  const traced = S.trace?.pictures[S.side];
  if (traced?.complete && traced.naturalWidth) overlay(traced);

  if (get('board.grid')) {
    ctx.lineWidth = 1;
    ctx.strokeStyle = 'rgba(255,255,255,.26)';
    ctx.font = `11px ${FONT}`;
    ctx.textAlign = 'left';
    const line = (x0, y0, x1, y1) => { ctx.beginPath(); ctx.moveTo(...at(x0, y0)); ctx.lineTo(...at(x1, y1)); ctx.stroke(); };
    const every = v.s < 4 ? 5 * step : step;
    for (let x = 0; x <= width + 1e-6; x += step) { line(x, 0, x, height); if (x % every === 0) { const [a, b] = at(x, 0); label(String(x), a + 3, b - 5, '#ddd'); } }
    for (let y = 0; y <= height + 1e-6; y += step) { line(0, y, width, y); if (y % every === 0) { const [a, b] = at(0, y); ctx.textAlign = 'right'; label(String(y), a - 5, b + 4, '#ddd'); ctx.textAlign = 'left'; } }
  }
  if (get('board.parts')) {
    ctx.font = `600 12px ${FONT}`;
    for (const k of S.known.filter((q) => q.side === S.side)) {
      const [a, b] = at(k.x0, k.y0);
      const [c, d] = at(k.x1, k.y1);
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = 'rgba(255,255,255,.75)';
      ctx.strokeRect(a, b, c - a, d - b);
      label(k.ref, a + 4, b + 14, '#fff');
    }
  }
  drawItems(v, at);
  if (S.tool === 'probe' || S.tool === 'measure') {
    ctx.lineWidth = 1;
    ctx.strokeStyle = 'rgba(61,220,132,.6)';
    for (const p of S.pins.filter((q) => M.onSide(q, S.side))) ctx.strokeRect(...at(p.x - p.w / 2, p.y - p.h / 2), p.w * v.s, p.h * v.s);
  }
  if (S.pin && M.onSide(S.pin, S.side)) {
    ctx.lineWidth = 3;
    ctx.strokeStyle = '#fff';
    ctx.strokeRect(...at(S.pin.x - S.pin.w / 2 - 0.05, S.pin.y - S.pin.h / 2 - 0.05), (S.pin.w + 0.1) * v.s, (S.pin.h + 0.1) * v.s);
  }
  drawReadings(v, at);
  drawMeasured(v, at);
  if (S.mark?.side === S.side) {
    ring(at, S.mark.x, S.mark.y, '#ffffff', Math.max(12, 0.5 * v.s), 3);
    ring(at, S.mark.x, S.mark.y, '#e5ba7d', Math.max(16, 0.5 * v.s + 4), 2);
  }
  if (box) {
    ctx.strokeStyle = M.KIND[S.tool]?.colour || '#fff';
    ctx.lineWidth = 2;
    ctx.setLineDash([4, 3]);
    const [a, b] = at(box.x0, box.y0);
    const [c, d] = at(box.x1, box.y1);
    ctx.strokeRect(a, b, c - a, d - b);
    ctx.setLineDash([]);
  }
}

function drawItems(v, at) {
  const numbers = get('board.numbers') && v.s > 14;
  const removed = get('board.removed');
  ctx.font = `11px ${FONT}`;
  for (const i of S.items) {
    if (i.side !== S.side || (i.removed && !removed && i.id !== S.picked)) continue;
    const [x, y] = at(i.x, i.y);
    if (x < -80 || y < -80 || x > S.size.w + 80 || y > S.size.h + 80) continue;
    const kind = M.KIND[i.kind] || M.KIND.part;
    const picked = i.id === S.picked;
    const hover = i.id === S.hover;
    const w = Math.max(4, (i.w / 2) * v.s + 2);
    const t = Math.max(4, (i.h / 2) * v.s + 2);
    ctx.lineWidth = picked ? 3.5 : hover ? 2.8 : 1.8;
    ctx.strokeStyle = i.removed ? RED : picked ? '#fff' : kind.colour;
    ctx.setLineDash(i.removed ? [5, 4] : []);
    ctx.beginPath();
    if (kind.round) ctx.ellipse(x, y, w, t, 0, 0, Math.PI * 2);
    else ctx.rect(x - w, y - t, w * 2, t * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    if (numbers || picked || hover) label(i.label, x + w + 3, y - t + 4, i.removed ? '#ff8a80' : picked ? '#fff' : kind.colour);
  }
}

function ring(at, x, y, colour, r, wide = 2.5) {
  const [a, b] = at(x, y);
  ctx.beginPath();
  ctx.arc(a, b, r, 0, Math.PI * 2);
  ctx.strokeStyle = colour;
  ctx.lineWidth = wide;
  ctx.stroke();
  return [a, b];
}

function drawReadings(v, at) {
  const r = Math.max(5, 0.35 * v.s);
  for (const q of S.hints) if (M.onSide(q, S.side)) ring(at, q.x, q.y, '#ffd400', Math.max(7, 0.5 * v.s));
  if (get('board.readings')) {
    ctx.font = `600 11px ${FONT}`;
    for (const p of S.probes) {
      const colour = p.result === 'connected' ? GREEN : RED;
      const a = p.a_side === S.side ? ring(at, +p.a_x_mm, +p.a_y_mm, colour, r) : null;
      const b = p.b_side === S.side ? ring(at, +p.b_x_mm, +p.b_y_mm, colour, r) : null;
      if (a && b) {
        ctx.beginPath();
        ctx.moveTo(...a);
        ctx.lineTo(...b);
        ctx.lineWidth = 2;
        ctx.setLineDash(p.result === 'connected' ? [] : [6, 4]);
        ctx.stroke();
        ctx.setLineDash([]);
      } else if (a || b) {
        const [x, y] = a || b;
        label(`to ${a ? p.b_label : p.a_label} (${a ? p.b_side : p.a_side})`, x + r + 4, y - 6, colour);
      }
    }
  }
  for (const e of [S.first, S.second]) if (e?.side === S.side) ring(at, e.x, e.y, '#fff', Math.max(8, 0.5 * v.s), 3);
}

const BLUE = '#75beff';
/** Where a lead goes, as a ring in its colour with its name. */
function lead(at, x, y, colour, text, v) {
  const r = Math.max(11, 0.6 * v.s);
  ring(at, x, y, '#fff', r, 7);
  const [a, b] = ring(at, x, y, colour, r, 4);
  ctx.font = `600 12px ${FONT}`;
  const wide = ctx.measureText(text).width + 12;
  ctx.fillStyle = colour;
  ctx.strokeStyle = '#fff';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.roundRect(a - wide / 2, b - r - 28, wide, 20, 4);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = '#fff';
  ctx.textAlign = 'center';
  ctx.fillText(text, a, b - r - 14);
  ctx.textAlign = 'left';
}
function drawMeasured(v, at) {
  const open = S.open.side && S.place === 'measure';
  ctx.font = `600 12px ${FONT}`;
  const used = new Map();
  for (const r of S.measurements) {
    if (r.side !== S.side || (r.value === '' ? !open : !get('board.values'))) continue;
    const [x, y] = at(+r.x_mm, +r.y_mm);
    ctx.beginPath();
    ctx.arc(x, y, 4, 0, Math.PI * 2);
    ctx.lineWidth = 2;
    const judged = Me.verdict(r);
    ctx.strokeStyle = ctx.fillStyle = judged === 'off' ? RED : judged ? GREEN : BLUE;
    if (r.value === '') { ctx.stroke(); continue; }
    ctx.fill();
    const line = used.get(r.label) || 0;          // more than one value at a point: one below the other
    used.set(r.label, line + 1);
    if (v.s > 9) label(Me.show(r.value, r.what), x + Math.max(open ? 20 : 9, 0.65 * v.s + (open ? 6 : 0)), y + 5 + 15 * line, ctx.fillStyle);
  }
  if (!open) return;
  const now = A.current();
  const own = S.tool === 'measure' ? { red: S.point, black: S.wantBlack ? null : A.blackLead() } : null;
  const red = own ? own.red : now && { side: now.side, x: +now.x_mm, y: +now.y_mm };
  const black = own ? own.black : now?.ref_side && { side: now.ref_side, x: +now.ref_x_mm, y: +now.ref_y_mm };
  if (black?.side === S.side) lead(at, black.x, black.y, '#111', 'black lead', v);
  if (red?.side === S.side) lead(at, red.x, red.y, '#c62828', 'red lead', v);
}

// ------------------------------------------------------------------ mouse, pen and touch

let held = null;                                    // the button that is down: { px, py, vx, vy, moved, click, menu }
let box = null;                                     // the box being drawn
let space = false;
export const hooks = { pointer() {}, menu() {} };   // the status bar and the right-click menu listen here

const pos = (e) => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
const cursor = () => { canvas.style.cursor = held?.moved || space ? 'grabbing' : S.tool === 'select' ? 'default' : S.tool === 'trace' ? 'pointer' : 'crosshair'; };

canvas.addEventListener('pointerdown', (e) => {
  const [px, py] = pos(e);
  canvas.focus({ preventScroll: true });
  canvas.setPointerCapture(e.pointerId);
  const [x, y] = M.toBoard(S.view, px, py);
  if (e.button === 0 && !space && A.isBox(S.tool)) box = { x0: x, y0: y, x1: x, y1: y };
  else held = { px, py, vx: S.view.x, vy: S.view.y, moved: false, click: e.button === 0 && !space, menu: e.button === 2 };
});
canvas.addEventListener('pointermove', (e) => {
  const [px, py] = pos(e);
  const [x, y] = M.toBoard(S.view, px, py);
  const slack = Math.max(0.25, 6 / S.view.s);
  hooks.pointer(x, y, (S.tool === 'probe' || S.tool === 'measure') && !held ? nice(M.endpoint({ side: S.side, x, y, pins: S.pins, items: S.items, slack }).label) : '');
  if (held) {
    if (Math.hypot(px - held.px, py - held.py) > 4) held.moved = true;
    if (held.moved) S.fitted = false;
    if (held.moved) S.view = { ...S.view, x: held.vx + px - held.px, y: held.vy + py - held.py };
    cursor();
    return draw();
  }
  if (box) {
    [box.x1, box.y1] = [x, y];
    return draw();
  }
  const list = S.items.filter((i) => !i.removed || get('board.removed'));
  const now = M.hit(list, S.side, x, y, slack)?.id || null;
  if (now !== S.hover) { S.hover = now; draw(); }
});
canvas.addEventListener('pointerup', (e) => {
  const [px, py] = pos(e);
  const was = held;
  const drawn = box;
  held = box = null;
  cursor();
  if (drawn) {
    const w = Math.abs(drawn.x1 - drawn.x0);
    const t = Math.abs(drawn.y1 - drawn.y0);
    if (w >= 0.15 && t >= 0.15) A.addItem(S.tool, (drawn.x0 + drawn.x1) / 2, (drawn.y0 + drawn.y1) / 2, w, t);
    return draw();
  }
  if (!was || was.moved) return changed();
  const [x, y] = M.toBoard(S.view, px, py);
  if (was.menu) hooks.menu(e.clientX, e.clientY, x, y);
  else if (was.click) A.clickAt(x, y);
});
const letGo = () => { held = box = null; space = false; cursor(); draw(); };
canvas.addEventListener('pointercancel', letGo);
window.addEventListener('blur', letGo);
canvas.addEventListener('pointerleave', () => { hooks.pointer(null); if (S.hover) { S.hover = null; draw(); } });
canvas.addEventListener('contextmenu', (e) => e.preventDefault());
canvas.addEventListener('wheel', (e) => {
  e.preventDefault();
  const [px, py] = pos(e);
  S.fitted = false;
  S.view = M.zoom(S.view, Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.045 : 0.0015)), px, py);
  draw();
  hooks.zoom?.();
}, { passive: false });
canvas.addEventListener('keydown', (e) => {
  if (e.key === ' ') { space = true; cursor(); e.preventDefault(); }
  const by = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] }[e.key];
  if (by && !e.ctrlKey && !e.altKey) { S.fitted = false; S.view = { ...S.view, x: S.view.x + by[0], y: S.view.y + by[1] }; e.preventDefault(); draw(); }
});
canvas.addEventListener('keyup', (e) => { if (e.key === ' ') { space = false; cursor(); } });
export { cursor };
export const pickedItem = () => item(S.picked);
