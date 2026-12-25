"""Find every via, test pad and component on the block maps, and keep the checked lists.

How it works: the solder mask has a colour of its own (measured by colour.py) and everything on it (pads,
via rings, parts, solder, print) does not. Separate detectors use that:
  via      a small dark hole with a bright ring all round it, and mask beyond the ring
  testpad  an evenly bright round disc with a darker edge all round it (0.8 to 2 mm)
  part     a component body: black (resistor, diode, transistor, chip) or tan (capacitor). Bright metal on two
           opposite sides makes it a part with two ends
  pad      the pins of a larger body: a row of bright metal along its edge

Printed letters and lines are found first and left out, so they are not taken for parts.

Usage (from your project folder):
  python find_features.py --detect     find everything, write data/features-auto.csv
  python find_features.py              apply data/review.csv, write the final lists
  python find_features.py --tiles      also write one review picture per 10 mm block

Run --detect once per map. It numbers what it finds (tv12 = top via 12, bc3 = bottom
part 3), and data/review.csv refers to those numbers, so detecting again after the
maps change can make the corrections point at the wrong items.

Reads   maps/top-grid.jpg, bottom-grid.jpg, data/outline.csv, holes.csv, review.csv,
        and, if present, data/known-parts.csv and placeholders.csv (boxes to keep clear)
Writes  data/features-auto.csv   raw detections
        data/vias.csv, testpads.csv, pads.csv, components.csv   final lists after the review
        work/review/<side>-c<col>-r<row>.jpg                    review pictures

review.csv columns: action,side,kind,id,x_mm,y_mm,w_mm,h_mm,note
  remove,<side>,,<id>            drop a wrong detection
  retype,<side>,<kind>,<id>      change what a detection is
  name,<side>,,<id>,,,,,<name>   call it by the name printed on the board, such as R7
  add,<side>,<kind>,<id>,x,y,w,h add something the detector missed; the id is optional
The review tool (review_tool.py) writes this file for you.

Tuned on one real board, green and two-layer. Needs Pillow and numpy only.
"""

import argparse
import csv
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import colour as K  # noqa: E402
import shapes as S  # noqa: E402

MAPS = BD.MAPS
PCB = BD.DATA
MARGIN, MAP_W_MM = BD.MARGIN, BD.MAP_W_MM
BW, BH = BD.BW, BD.BH
WORK = 32.0                      # px per mm used for detection
KINDS = ("via", "testpad", "smallpad", "pad", "part")
PREFIX = {"via": "v", "testpad": "p", "smallpad": "s", "part": "c", "pad": "n"}
AUTO = ["id", "side", "kind", "x_mm", "y_mm", "w_mm", "h_mm", "body", "axis", "middle_mm", "of"]

rows = BD.rows


def map_path(side):
    p = os.path.join(MAPS, "%s-grid.jpg" % side)
    return p if os.path.exists(p) else os.path.join(MAPS, "%s-detail.jpg" % side)


def even_light(rgb):
    """Each 10 mm block is a photo of its own, some darker than others. Bring the solder mask in every block to the
    same brightness, so a part that lies across two blocks looks the same in both."""
    mask, lum = K.is_mask(rgb, K.of_board()), rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    a, b = int(round(MARGIN * WORK)), int(BD.STEP * WORK)
    middle, seen = float(np.median(lum[mask])) if mask.any() else 0.0, []
    for r in range(BD.ROWS):
        for c in range(BD.COLS):
            win = (slice(a + r * b, a + r * b + b), slice(a + c * b, a + c * b + b))
            m = mask[win]
            if m.size and m.mean() > 0.1:
                seen.append((win, middle / max(1.0, float(np.median(lum[win][m])))))
    out = rgb.copy()
    for win, gain in seen:
        out[win] = np.minimum(255, rgb[win] * min(1.8, max(0.55, gain)))
    return out


class View:
    """One side's map at WORK pixels per mm, with the masks every detector needs."""

    def __init__(self, side):
        self.side = side
        full = Image.open(map_path(side)).convert("RGB")
        W, H = int(round(MAP_W_MM * WORK)), int(round(MAP_W_MM * WORK * full.height / full.width))
        rgb = even_light(np.asarray(full.resize((W, H), Image.LANCZOS), np.float32))
        self.W, self.H, self.rgb = W, H, rgb
        self.lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
        self.top, self.low = rgb.max(axis=2), rgb.min(axis=2)
        self.sat = (self.top - self.low) / (self.top + 1)
        self.mask = K.is_mask(rgb, K.of_board())

        # the board, a little inside its outline, without the large holes
        m = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m)
        d.polygon([(self.px(float(r["x_mm"])), self.px(float(r["y_mm"]))) for r in rows("outline.csv")], fill=255)
        for r in rows("holes.csv"):
            cx, cy, rr = self.px(float(r["x_mm"])), self.px(float(r["y_mm"])), (float(r["dia_mm"]) / 2 + 0.5) * WORK
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=0)
        whole = np.asarray(m) > 0
        self.inside = S.shrink(whole, 2 * int(0.3 * WORK) + 1)
        self.well_inside = S.shrink(whole, 2 * int(1.0 * WORK) + 1)

        self.known = np.zeros((H, W), bool)
        self.sockets = []
        for r in rows("known-parts.csv"):
            if r["side"] == side or r["ref"].startswith("J"):
                self._keep_clear(r)
                if r["ref"].startswith("J"):
                    self.sockets.append(r)
        for r in rows("placeholders.csv"):
            if (r.get("side") or "top") == side:
                self._keep_clear(r)

        # printed letters and lines: pale, without colour, thin, and standing on the mask
        pale = ~self.mask & (self.top > 90) & (self.sat < 0.28)
        thin = pale & ~S.grow(S.open_(pale, 2 * int(0.17 * WORK) + 1), 5)
        on_mask = S.conv(self.mask, S.disc(0.55 * WORK)) > 0.35
        self.printed = S.grow(thin & on_mask, 5)
        bare = self.lum[self.mask & self.inside]
        self.mask_lum = float(np.median(bare)) if bare.size else 60.0
        # how bright the mask is near each pixel, over about 3 mm
        k, m = S.disc(3.0 * WORK / 8), (self.mask & self.inside)[::8, ::8].astype(np.float32)
        near = S.conv(self.lum[::8, ::8] * m, k) / np.maximum(S.conv(m, k), 0.02)
        near = np.where(S.conv(m, k) > 0.05, near, self.mask_lum).astype(np.float32)
        self.near_mask = np.asarray(Image.fromarray(near).resize((W, H), Image.BILINEAR))

    def _keep_clear(self, r):
        a = [int(self.px(float(r[k]))) for k in ("x0_mm", "y0_mm", "x1_mm", "y1_mm")]
        self.known[max(0, a[1] - 6):a[3] + 6, max(0, a[0] - 6):a[2] + 6] = True

    @staticmethod
    def px(v):
        return (v + MARGIN) * WORK

    @staticmethod
    def mm(v):
        return (v + 0.5) / WORK - MARGIN

    def in_socket(self, x, y):
        return any(float(b["x0_mm"]) - 0.2 <= x <= float(b["x1_mm"]) + 0.2 and
                   float(b["y0_mm"]) - 0.2 <= y <= float(b["y1_mm"]) + 0.2 for b in self.sockets)


def eighths(kernel):
    """A ring-shaped kernel cut in eight slices of 45 degrees, each adding up to 1."""
    n = kernel.shape[0] // 2
    y, x = np.mgrid[-n:n + 1, -n:n + 1]
    ang = np.degrees(np.arctan2(y, x)) % 360
    for k in range(8):
        q = kernel * ((ang >= k * 45) & (ang < k * 45 + 45))
        yield q / q.sum()


def find_vias(v, lum, other):
    """A small hole clearly darker than the ring round it. The ring is not mask all round and is evenly bright;
    beyond the ring it is mostly mask. Brightness is compared close by, so a block from a darker photo works the
    same as a bright one."""
    ring = S.disc(0.31 * WORK, 0.16 * WORK)
    m_core, m_ring = lum(S.disc(0.085 * WORK)), lum(ring)
    far = other(S.disc(0.66 * WORK, 0.46 * WORK))
    o_min = l_min = None
    for q in eighths(ring):
        o, l = other(q), lum(q)
        o_min = o if o_min is None else np.minimum(o_min, o)
        l_min = l if l_min is None else np.minimum(l_min, l)
    darker = (m_ring - m_core) / (m_ring + 1.0)
    # the ring must be evenly bright all round: a black part between two silver ends is not
    score = darker * (darker > 0.33) * (o_min > 0.45) * (l_min > 0.62 * m_ring) * (far < 0.55) * (m_ring > 55) * v.inside
    out = []
    for y, x in S.peaks(score, 0.33, 0.45 * WORK):
        xm, ym = v.mm(x), v.mm(y)
        if v.known[y, x] and not v.in_socket(xm, ym):
            continue
        # the middle of a printed O, Q or 8 is mask, about as light as the mask next to it; a hole is much darker
        core = v.mask[max(0, y - 2):y + 3, max(0, x - 2):x + 3]
        if core.mean() > 0.5 and m_core[y, x] > 0.5 * v.near_mask[y, x]:
            continue
        # nor is a corner of a printed line: no darker inside than the mask next to it, and more print beyond
        if m_core[y, x] > 0.92 * v.near_mask[y, x] and far[y, x] > 0.4:
            continue
        out.append(dict(kind="via", x=xm, y=ym, w=0.62, h=0.62))
    return out


def find_testpads(v, lum, other, vias):
    """An evenly bright round disc with a darker edge all round it."""
    best = np.zeros((v.H, v.W), np.float32)
    best_d = np.zeros((v.H, v.W), np.float32)
    lum2 = S.Smooth(v.lum * v.lum, int(2.6 * WORK))
    bright = np.maximum(95.0, 1.6 * v.near_mask)          # compared with the mask near it: photos differ
    for dmm in (0.8, 1.0, 1.2, 1.5, 2.0):
        r = dmm / 2 * WORK
        kin = S.disc(r - 1.0)
        m_in = lum(kin)
        spread = np.sqrt(np.maximum(lum2(kin) - m_in * m_in, 0))
        o_in = other(kin)
        worst = None
        for q in eighths(S.disc(r + 0.22 * WORK, r + 0.05 * WORK)):     # every slice must be darker
            m = lum(q)
            worst = m if worst is None else np.maximum(worst, m)
        score = (m_in - worst) * (o_in > 0.85) * (m_in > bright) * (spread < 34) * (m_in - worst > 22)
        better = score > best * 0.92          # prefer the larger size when it fits about as well
        best = np.where(better, np.maximum(score, best), best)
        best_d = np.where(better & (score > 0), dmm, best_d)
    at_via = np.zeros((v.H, v.W), bool)
    for f in vias:
        cx, cy = int(v.px(f["x"])), int(v.px(f["y"]))
        at_via[max(0, cy - 14):cy + 15, max(0, cx - 14):cx + 15] = True
    best *= v.inside & ~v.known & ~at_via
    out, tan = [], is_tan(v)
    for y, x in S.peaks(best, 22.0, 0.6 * WORK):
        dmm = float(best_d[y, x]) or 1.0
        rr = max(2, int(dmm / 2 * WORK * 0.7))
        if tan[max(0, y - rr):y + rr + 1, max(0, x - rr):x + rr + 1].mean() > 0.5:
            continue                          # a capacitor body, not a pad
        out.append(dict(kind="testpad", x=v.mm(x), y=v.mm(y), w=dmm, h=dmm))
    return out


def is_tan(v, most=0.52):
    """The colour of a ceramic capacitor. Gold is the same hue, only stronger: over 0.52 it can be either."""
    R, G, B = v.rgb[..., 0], v.rgb[..., 1], v.rgb[..., 2]
    return (R - B > 40) & (R > G) & (v.sat > 0.25) & (v.sat < most) & (v.top > 102) & (v.top < 246)


def find_bodies(v, testpads):
    """Component bodies: black (resistors, diodes, transistors, chips) and tan (capacitors)."""
    free = v.inside & ~v.known & ~v.printed & ~v.mask
    shiny = v.lum[(v.sat < 0.28) & (v.top > 90) & free]
    dark = min(165.0, 0.82 * float(np.percentile(shiny, 85))) if shiny.size else 165.0     # a dim photo has dim silver
    masks = {"black": (v.sat < 0.36) & (v.lum > 10) & (v.lum < dark) & free, "tan": is_tan(v, 0.6) & free}
    out = []
    for body, mk in masks.items():
        lab, n = S.label(S.open_(S.close(mk, 11), 7))     # fill print and a diode's stripe, drop thin bits
        st = S.stats(lab, n)
        for i in range(1, n + 1):
            x0, y0, x1, y1 = int(st["x0"][i]), int(st["y0"][i]), int(st["x1"][i]) + 1, int(st["y1"][i]) + 1
            w, h = (x1 - x0) / WORK, (y1 - y0) / WORK
            if min(w, h) < 0.3 or max(w, h) > 26.0 or st["area"][i] < 0.5 * w * h * WORK * WORK:
                continue
            if mk[y0:y1, x0:x1].mean() < 0.4:             # mostly filled in: a clump of print, not a body
                continue
            xm, ym = (x0 + x1) / 2 / WORK - MARGIN, (y0 + y1) / 2 / WORK - MARGIN
            if any(math.hypot(f["x"] - xm, f["y"] - ym) < f["w"] / 2 for f in testpads):
                continue
            gold = body == "tan" and np.median(v.sat[y0:y1, x0:x1][mk[y0:y1, x0:x1]]) > 0.5
            out.append(dict(kind="part", x=xm, y=ym, w=w, h=h, body=body, gold=bool(gold)))
    return out


def join_bodies(parts):
    """Put the pieces of one component together (a capacitor's body and its dark ends, for example)."""
    parts = list(parts)
    merged = True
    while merged:
        merged = False
        for i in range(len(parts)):
            for k in range(i + 1, len(parts)):
                p1, p2 = parts[i], parts[k]
                gx = abs(p1["x"] - p2["x"]) - (p1["w"] + p2["w"]) / 2
                gy = abs(p1["y"] - p2["y"]) - (p1["h"] + p2["h"]) / 2
                if gx < 0.12 and gy < 0.12 and min(gx, gy) < -0.2:
                    x0 = min(p1["x"] - p1["w"] / 2, p2["x"] - p2["w"] / 2)
                    x1 = max(p1["x"] + p1["w"] / 2, p2["x"] + p2["w"] / 2)
                    y0 = min(p1["y"] - p1["h"] / 2, p2["y"] - p2["h"] / 2)
                    y1 = max(p1["y"] + p1["h"] / 2, p2["y"] + p2["h"] / 2)
                    big = p1 if p1["w"] * p1["h"] >= p2["w"] * p2["h"] else p2
                    if max(x1 - x0, y1 - y0) > max(4.5, 1.1 * max(big["w"], big["h"])):
                        continue
                    body = "tan" if "tan" in (p1["body"], p2["body"]) else big["body"]
                    parts[i] = dict(kind="part", x=(x0 + x1) / 2, y=(y0 + y1) / 2, w=x1 - x0, h=y1 - y0, body=body,
                                    gold=big["gold"])
                    del parts[k]
                    merged = True
                    break
            if merged:
                break
    return parts


def find_metal(v):
    """Bare metal: not mask, not print, not a capacitor, and brighter than the mask."""
    return ~v.mask & ~v.printed & ~is_tan(v, 0.6) & (v.lum > max(95.0, 1.35 * v.mask_lum)) & v.inside


def add_ends(v, metal, p):
    """If a small body has metal on two opposite sides, make its box cover both ends. Sets axis and middle (the
    length between the ends, which does not conduct)."""
    if max(p["w"], p["h"]) > 5.2 or min(p["w"], p["h"]) > 3.4:
        return
    cx, cy = int(v.px(p["x"])), int(v.px(p["y"]))
    best = None
    for axis in ("x", "y"):
        at, across, long_, wide = (cx, cy, p["w"], p["h"]) if axis == "x" else (cy, cx, p["h"], p["w"])
        half = max(2, int(wide * WORK / 3))
        shiny = (metal if axis == "x" else metal.T)[max(0, across - half):across + half + 1].mean(axis=0)
        mask = (v.mask if axis == "x" else v.mask.T)[max(0, across - half):across + half + 1].mean(axis=0)
        reach = int((long_ / 2 + 1.3) * WORK)
        ends = []
        for way in (-1, 1):
            line = [at + way * k for k in range(reach) if 0 <= at + way * k < len(shiny)]
            edge = next((k for k, q in enumerate(line) if mask[q] > 0.6), None)      # where the board begins again
            if edge is None:
                break
            out = next((k for k in range(edge, max(0, edge - 6), -1) if shiny[line[k]] > 0.55), None)
            if out is None:
                break
            into = out
            while into > 0 and (shiny[line[into - 1]] > 0.55 or into > 1 and shiny[line[into - 2]] > 0.55):
                into -= 1
            if out - into + 1 < 0.12 * WORK or into < 0.08 * WORK:
                break
            ends.append((into, out + 1))
        if len(ends) == 2:
            size = [q[1] - q[0] for q in ends]
            if max(size) < 3.5 * min(size) and (best is None or sum(size) > best[0]):
                best = (sum(size), axis, ends)
    if best is None:
        return
    _, axis, (one, two) = best
    lo, hi = (cx if axis == "x" else cy) - one[1], (cx if axis == "x" else cy) + two[1]
    p["axis"], p["middle"] = axis, (one[0] + two[0]) / WORK
    if axis == "x":
        p["x"], p["w"] = (lo + hi) / 2 / WORK - MARGIN, (hi - lo) / WORK
    else:
        p["y"], p["h"] = (lo + hi) / 2 / WORK - MARGIN, (hi - lo) / WORK


def find_pins(v, metal, p):
    """The pins along the edges of a larger body: bright metal that touches it."""
    if p.get("axis") or min(p["w"], p["h"]) < 1.0:
        return []
    x0, x1 = int(v.px(p["x"] - p["w"] / 2)), int(v.px(p["x"] + p["w"] / 2))
    y0, y1 = int(v.px(p["y"] - p["h"] / 2)), int(v.px(p["y"] + p["h"] / 2))
    near, far = int(0.35 * WORK), int(2.4 * WORK)
    X0, Y0 = max(0, x0 - far), max(0, y0 - far)
    win = metal[Y0:y1 + far, X0:x1 + far].copy()
    win[max(0, y0 + 3 - Y0):y1 - 3 - Y0, max(0, x0 + 3 - X0):x1 - 3 - X0] = False
    lab, n = S.label(S.open_(win, 3))
    st = S.stats(lab, n)
    pins = []
    for i in range(1, n + 1):
        a0, b0, a1, b1 = st["x0"][i] + X0, st["y0"][i] + Y0, st["x1"][i] + 1 + X0, st["y1"][i] + 1 + Y0
        w, h = (a1 - a0) / WORK, (b1 - b0) / WORK
        if not (0.13 <= min(w, h) <= 1.6 and max(w, h) <= 2.4) or st["area"][i] < 0.6 * w * h * WORK * WORK:
            continue
        gap_x, gap_y = max(x0 - a1, a0 - x1), max(y0 - b1, b0 - y1)
        beside = (gap_x > -near and gap_x < near and b0 > y0 - near and b1 < y1 + near)
        above = (gap_y > -near and gap_y < near and a0 > x0 - near and a1 < x1 + near)
        if beside or above:
            pins.append(dict(kind="pad", x=(a0 + a1) / 2 / WORK - MARGIN, y=(b0 + b1) / 2 / WORK - MARGIN, w=w, h=h, body=""))
    return pins if len(pins) >= 2 else []


def find_gold(v, testpads):
    """Rough gold pads: solid round gold with a grainy surface (the disc detector wants a smooth one)."""
    R, G, B = v.rgb[..., 0], v.rgb[..., 1], v.rgb[..., 2]
    gold = (R - B > 85) & (R > G + 12) & (v.sat > 0.5) & (v.top > 102) & v.inside & ~v.known & ~v.mask
    lab, n = S.label(S.close(gold, 5))
    st = S.stats(lab, n)
    out = []
    for i in range(1, n + 1):
        w, h = (st["x1"][i] - st["x0"][i] + 1) / WORK, (st["y1"][i] - st["y0"][i] + 1) / WORK
        lo, hi = min(w, h), max(w, h)
        if not (0.7 <= lo and hi <= 2.4 and hi <= 1.3 * lo):
            continue
        if not (0.66 <= st["area"][i] / (w * h * WORK * WORK) <= 0.92):
            continue
        xm = (st["x0"][i] + st["x1"][i] + 1) / 2 / WORK - MARGIN
        ym = (st["y0"][i] + st["y1"][i] + 1) / 2 / WORK - MARGIN
        if any(math.hypot(q["x"] - xm, q["y"] - ym) < 0.6 for q in testpads):
            continue
        out.append(dict(kind="testpad", side=v.side, x=xm, y=ym, w=(w + h) / 2, h=(w + h) / 2, body=""))
    return out


def inside_box(f, q, grow=0.05):
    return abs(f["x"] - q["x"]) < q["w"] / 2 + grow and abs(f["y"] - q["y"]) < q["h"] / 2 + grow


def in_order(f):
    return int(f["y"] // 10), int(f["x"] // 10), round(f["y"]), f["x"]


def detect(side):
    v = View(side)
    lum = S.Smooth(v.lum, int(2.6 * WORK))
    other = S.Smooth(~v.mask, int(2.6 * WORK))
    vias = find_vias(v, lum, other)
    testpads = find_testpads(v, lum, other, vias)
    parts = []
    for f in find_bodies(v, testpads):
        yy, xx = int(v.px(f["y"])), int(v.px(f["x"]))
        if not v.well_inside[min(v.H - 1, max(0, yy)), min(v.W - 1, max(0, xx))]:
            continue                          # edge plating, not a part
        if max(f["w"], f["h"]) < 0.9 and any(math.hypot(q["x"] - f["x"], q["y"] - f["y"]) < 0.4 for q in vias):
            continue                          # the dark hole of a via
        parts.append(f)
    parts = join_bodies(parts)
    metal = find_metal(v)
    for p in parts:
        add_ends(v, metal, p)
    # so strong a tan is a capacitor only if it has its two metal ends; if not, it is a gold pad
    parts = [p for p in parts if not p.pop("gold") or p.get("axis")]
    # a crumb of a part that has just been found whole
    parts = [p for p in parts if not any(q is not p and q["w"] * q["h"] > 1.5 * p["w"] * p["h"] and inside_box(p, q, -0.02)
                                         for q in parts)]
    pins = []
    for p in parts:
        p["pins"] = find_pins(v, metal, p)
        pins += p["pins"]
    vias = [f for f in vias if not any(inside_box(f, q) for q in parts) and not any(inside_box(f, q, -0.1) for q in pins)]
    testpads = [f for f in testpads if not any(inside_box(f, q, 0.15) for q in parts + pins)]

    feats = sorted(vias + testpads + parts, key=in_order)
    count = {}
    for f in feats:
        f["side"] = side
        count[f["kind"]] = count.get(f["kind"], 0) + 1
        f["id"] = "%s%s%d" % (side[0], PREFIX[f["kind"]], count[f["kind"]])
    # Added last, with ids of their own (tg1, tn1, ...), so the other ids stay put
    rough = sorted((f for f in find_gold(v, testpads) if not any(inside_box(f, q) for q in parts)), key=in_order)
    for k, f in enumerate(rough, 1):
        f["id"] = "%sg%d" % (side[0], k)
    # a "via" or "part" found on the grain of one of these pads is not real
    feats = [f for f in feats if f["kind"] == "testpad" or
             not any(math.hypot(q["x"] - f["x"], q["y"] - f["y"]) < q["w"] / 2 for q in rough)]
    n = 0
    for p in feats:
        for q in p.pop("pins", ()):
            n += 1
            q.update(side=side, id="%s%s%d" % (side[0], PREFIX["pad"], n), of=p["id"])
    return feats + rough + [q for q in pins if "id" in q]


def size_class(f):
    lo, hi = min(f["w"], f["h"]), max(f["w"], f["h"])
    # sizes include the terminals and solder, so they run larger than the bare part
    table = (("0402", 1.45, 0.85), ("0603", 2.2, 1.25), ("0805", 2.9, 1.7), ("1206", 4.0, 2.2))
    for name, a, b in table:
        if hi <= a and lo <= b:
            return ("C" if f.get("body") == "tan" else "R/C") + name
    if hi <= 3.6 and lo <= 3.0:
        return "SOT-23 size"
    if hi <= 4.6 and lo <= 2.2:
        return "SOD-123 size"
    return "larger part"


def number(v, other=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return other


def load_auto():
    return [dict(id=r["id"], side=r["side"], kind=r["kind"], x=float(r["x_mm"]), y=float(r["y_mm"]), w=float(r["w_mm"]),
                 h=float(r["h_mm"]), body=r.get("body") or "", axis=r.get("axis") or "", middle=number(r.get("middle_mm")),
                 of=r.get("of") or "", note="") for r in rows("features-auto.csv")]


def write_auto(feats):
    BD.write_rows("features-auto.csv", AUTO, [
        [f["id"], f["side"], f["kind"]] + ["%.2f" % f[k] for k in ("x", "y", "w", "h")]
        + [f.get("body", ""), f.get("axis", ""), "%.2f" % f["middle"] if f.get("axis") else "", f.get("of", "")] for f in feats])


NAMED = {"testpad": "TP", "smallpad": "TP", "pad": "SP", "part": "X"}


def on_board(f):
    return (f["side"] != "top",) + in_order(f)


def apply_review(feats, review=None, say=print):
    """The list after the corrections. An added item keeps the id in its row; older rows without one are numbered
    in order, round the ids that are taken."""
    by_id = {f["id"]: f for f in feats}
    out = list(feats)
    count = dict.fromkeys(NAMED.values(), 0)

    def number_it(f):
        """The number in its final name. Given once, so a correction does not rename the other items."""
        prefix = NAMED.get(f["kind"])
        if prefix and prefix != f.get("prefix"):
            count[prefix] += 1
            f["prefix"], f["nr"] = prefix, count[prefix]
    for f in sorted(feats, key=on_board):
        number_it(f)
    review = rows("review.csv") if review is None else review
    taken = set(by_id) | {(r.get("id") or "").strip() for r in review if (r.get("action") or "").strip() == "add"}
    n_add = 0
    for r in review:
        act = (r.get("action") or "").strip()
        if not act or act.startswith("#"):
            continue
        rid = (r.get("id") or "").strip()
        if act == "add":
            n_add += 1
            while not rid and "%sa%d" % (r["side"][0], n_add) in taken:
                n_add += 1
            f = dict(id=rid or "%sa%d" % (r["side"][0], n_add), side=r["side"], kind=r["kind"], x=number(r["x_mm"], None),
                     y=number(r["y_mm"], None), w=number(r["w_mm"], 0.6) or 0.6, h=number(r["h_mm"], 0.6) or 0.6, body="",
                     axis="", middle=0.0, of="", note=r.get("note") or "added by hand")
            if f["x"] is None or f["y"] is None or f["kind"] not in KINDS or f["side"] not in ("top", "bottom"):
                say("review.csv: left out an added item that cannot be read: %s" % dict(r))
                continue
            taken.add(f["id"])
            by_id[f["id"]] = f
            number_it(f)
            out.append(f)
            continue
        f = by_id.get(rid)
        if f is None:
            say("review.csv: unknown id %r" % r.get("id"))
            continue
        if act == "remove":
            if f in out:
                out.remove(f)
        elif act == "retype":
            f["kind"] = r["kind"]
            number_it(f)
            if r.get("w_mm"):
                f["w"], f["h"] = number(r["w_mm"], f["w"]), number(r["h_mm"], f["h"])
            f["axis"] = f["axis"] if r["kind"] == "part" else ""
            f["note"] = r.get("note") or ""
        elif act == "name":
            f["name"] = (r.get("note") or "").strip()
    used = {}
    for f in out:
        name = f.get("name")
        if name and used.setdefault(name.lower(), f["id"]) != f["id"]:
            say("review.csv: %s and %s are both named %s: only the first one is" % (used[name.lower()], f["id"], name))
            f["name"] = ""
    return out


def merge_vias(final, tol=0.7):
    vias = []
    for side in ("top", "bottom"):
        for f in final:
            if f["kind"] != "via" or f["side"] != side:
                continue
            best, bd = None, tol
            for v in vias:
                dd = math.hypot(v["x"] - f["x"], v["y"] - f["y"])
                if dd < bd and not v[side]:
                    best, bd = v, dd
            if best:
                best["x"], best["y"], best[side] = (best["x"] + f["x"]) / 2, (best["y"] + f["y"]) / 2, f["id"]
            else:
                vias.append(dict(x=f["x"], y=f["y"], top=f["id"] if side == "top" else "", bottom=f["id"] if side == "bottom" else ""))
    vias.sort(key=lambda v: (int(v["y"] // 10), int(v["x"] // 10), round(v["y"]), v["x"]))
    return vias


COL = {"via": (0, 255, 255), "testpad": (255, 0, 255), "smallpad": (255, 128, 0), "pad": (255, 154, 60), "part": (255, 255, 0)}


def write_tiles(feats, only=None, pp=80.0, pad=1.0, sides=("top", "bottom"), mark=()):
    out = os.path.join(BD.WORK, "review")
    os.makedirs(out, exist_ok=True)
    f_id = f_ax = BD.font(15)
    for side in sides:
        im = Image.open(map_path(side)).convert("RGB")
        mp = im.width / MAP_W_MM
        fs = [f for f in feats if f["side"] == side]
        for r in range(BD.ROWS):
            for c in range(BD.COLS):
                if only and (side, c, r) not in only:
                    continue
                x0, y0 = c * 10 - pad, r * 10 - pad
                span = 10 + 2 * pad
                box = [int(round((v + MARGIN) * mp)) for v in (x0, y0, x0 + span, y0 + span)]
                t = im.crop(box).resize((int(span * pp), int(span * pp)), Image.LANCZOS)
                d = ImageDraw.Draw(t)
                for k in range(0, int(span) + 1):
                    mmx, mmy = c * 10 - 1 + k, r * 10 - 1 + k
                    X = (mmx - x0) * pp
                    Y = (mmy - y0) * pp
                    big = (k - 1) % 5 == 0
                    d.line((X, 0, X, 22 if big else 9), fill=(255, 255, 255), width=1)
                    d.line((0, Y, 22 if big else 9, Y), fill=(255, 255, 255), width=1)
                    if big:
                        d.text((X + 3, 6), str(mmx), fill=(255, 255, 255), font=f_ax, stroke_width=2, stroke_fill=(0, 0, 0))
                        d.text((6, Y + 2), str(mmy), fill=(255, 255, 255), font=f_ax, stroke_width=2, stroke_fill=(0, 0, 0))
                # the 10 mm block itself
                d.rectangle((pad * pp, pad * pp, (pad + 10) * pp, (pad + 10) * pp), outline=(255, 255, 255), width=1)
                for f in fs:
                    if not (x0 <= f["x"] <= x0 + span and y0 <= f["y"] <= y0 + span):
                        continue
                    X, Y = (f["x"] - x0) * pp, (f["y"] - y0) * pp
                    col = COL[f["kind"]]
                    if f.get("extra"):
                        col = (255, 255, 255)          # a suggestion, not in the list yet
                    elif f["id"] in mark:
                        col = (255, 40, 40)            # flagged for a closer look
                    hw, hh = f["w"] / 2 * pp + 3, f["h"] / 2 * pp + 3
                    if f["kind"] in ("part", "pad"):
                        d.rectangle((X - hw, Y - hh, X + hw, Y + hh), outline=col, width=2)
                        d.text((X - hw + 2, Y - hh - 17), f["id"], fill=col, font=f_id, stroke_width=2, stroke_fill=(0, 0, 0))
                    else:
                        d.ellipse((X - hw, Y - hh, X + hw, Y + hh), outline=col, width=2)
                        d.text((X + hw - 2, Y - hh - 8), f["id"], fill=col, font=f_id, stroke_width=2, stroke_fill=(0, 0, 0))
                t.save(os.path.join(out, "%s-c%d-r%d.jpg" % (side, c, r)), quality=84)


def final_lists(final):
    """The checked items under their final names: the name given by hand, or TP1.. for test pads, SP1.. for solder
    pads, X1.. for parts. A number that was given to another item by hand is replaced by one nobody has."""
    given = {(f.get("name") or "").lower() for f in final}
    final = [f if "nr" in f else dict(f, nr=0) for f in final]

    def of(*kinds):
        return sorted((f for f in final if f["kind"] in kinds), key=on_board)

    def named(prefix, items):
        out, spare = [], max([len(items)] + [f["nr"] for f in items])
        for i, f in enumerate(items, 1):
            name = f.get("name") or "%s%d" % (prefix, f["nr"] or i)
            while not f.get("name") and name.lower() in given:
                spare += 1
                name = "%s%d" % (prefix, spare)
            out.append(dict(f, id=name, source_id=f["id"]))
        return out
    out = dict(testpads=named("TP", of("testpad", "smallpad")), pads=named("SP", of("pad")), parts=named("X", of("part")))
    for f in out["testpads"]:
        f["dia"] = (f["w"] + f["h"]) / 2
    for f in out["parts"]:                        # ends that were not seen, but the shape says there are two
        lo, hi = min(f["w"], f["h"]), max(f["w"], f["h"])
        if not f["axis"] and 1.4 * lo <= hi <= 3.6 and not any(q["of"] == f["source_id"] for q in out["pads"]):
            f["axis"], f["middle"] = ("x" if f["w"] >= f["h"] else "y"), 0.44 * hi
    return out


def write_lists(final):
    """Write the four final lists. Returns a few lines that say what is in them."""
    said = []
    vias = merge_vias(final)
    BD.write_rows("vias.csv", ["id", "x_mm", "y_mm", "seen_top", "seen_bottom", "top_id", "bottom_id"],
                  [[i, "%.2f" % v["x"], "%.2f" % v["y"], int(bool(v["top"])), int(bool(v["bottom"])), v["top"], v["bottom"]]
                   for i, v in enumerate(vias, 1)])
    lists = final_lists(final)

    def mm(f, *keys):
        return ["%.2f" % f[k] for k in keys]
    BD.write_rows("testpads.csv", ["id", "side", "kind", "x_mm", "y_mm", "dia_mm", "source_id"],
                  [[f["id"], f["side"], f["kind"]] + mm(f, "x", "y", "dia") + [f["source_id"]] for f in lists["testpads"]])
    BD.write_rows("pads.csv", ["id", "side", "x_mm", "y_mm", "w_mm", "h_mm", "note", "source_id", "of"],
                  [[f["id"], f["side"]] + mm(f, "x", "y", "w", "h") + [f["note"], f["source_id"], f["of"]] for f in lists["pads"]])
    BD.write_rows("components.csv", ["id", "side", "x_mm", "y_mm", "w_mm", "h_mm", "body", "size_class", "source_id", "note",
                                     "axis", "middle_mm"],
                  [[f["id"], f["side"]] + mm(f, "x", "y", "w", "h")
                   + [f["body"], size_class(f), f["source_id"], f["note"], f["axis"], "%.2f" % f["middle"] if f["axis"] else ""]
                   for f in lists["parts"]])
    for side in ("top", "bottom"):
        c = {k: sum(1 for f in final if f["side"] == side and f["kind"] == k) for k in KINDS}
        said.append("%s: %d vias, %d test pads, %d solder pads, %d parts"
                    % (side, c["via"], c["testpad"] + c["smallpad"], c["pad"], c["part"]))
    said.append("vias after merging both sides: %d (%d seen on both)" % (len(vias), sum(1 for v in vias if v["top"] and v["bottom"])))
    return said


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--detect", action="store_true", help="find everything again; do this once per map")
    ap.add_argument("--tiles", action="store_true", help="also write one review picture per 10 mm block")
    ap.add_argument("--side", default="", help="with --tiles: only this side")
    ap.add_argument("--extra", default="", help="with --tiles: also draw the suggestions in this CSV (white)")
    ap.add_argument("--mark", default="", help="with --tiles: draw these ids in red (space or comma separated)")
    a = ap.parse_args()
    if a.detect:
        write_auto(detect("top") + detect("bottom"))
    final = apply_review(load_auto())
    print("\n".join(write_lists(final)))
    if a.tiles:
        shown = list(final)
        if a.extra:
            with open(a.extra, newline="", encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    shown.append(dict(id=r["id"], side=r["side"], kind=r["kind"], x=float(r["x_mm"]), y=float(r["y_mm"]),
                                      w=float(r["w_mm"]), h=float(r["h_mm"]), extra=True))
        write_tiles(shown, sides=(a.side,) if a.side else ("top", "bottom"), mark=set(a.mark.replace(",", " ").split()))
        print("review pictures written to work/review/")


if __name__ == "__main__":
    main()
