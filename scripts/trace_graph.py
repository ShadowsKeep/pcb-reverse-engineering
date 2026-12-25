"""What is connected to what: one model for the net list and for "Follow a trace" in the editor.

  pieces   areas of touching copper under the solder mask, one side at a time (from copper.py)
  spots    things copper can end at: vias, test pads, chip pins, solder pads and the two ends of small parts
  links    a piece and a spot that belong together, and two pieces that go on across a 10 mm block edge

A trace that belongs to a pad ends there; one that does not, only passes by. Both can be equally close, so
closeness alone is not enough. Each trace is worn down to a thin line, and each loose end of that line is
followed on in its own direction for a short way: the spot it runs into is the one it belongs to. Wide areas
have no ends. They belong to a pad when they touch it over a good part of its edge.

Every link has a `sure` value from 0 to 1. A connection is as sure as the weakest link on its best path.
Multimeter readings (data/probes.csv) are facts and win over the picture: "connected" joins two spots, "open"
cuts the weakest place between them.

What this cannot see: copper under a part, inside the board, or below a label. An end that runs into nothing is
listed as a loose end, because there is often a missed via or a hidden stretch there.

Needs Pillow and numpy.
"""

import base64
import io
import math
import os
import re
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import colour as K  # noqa: E402
import copper as C  # noqa: E402
import find_features as F  # noqa: E402
import shapes as S  # noqa: E402

PP = C.PP
px = C.px
SIDES = ("top", "bottom")
WEAR = 12                        # rounds of wearing down: lines up to 0.6 mm wide become thin lines
BACK = 14                        # pixels at the end of a line that give its direction
CRUMB = 0.09                     # mm2: a smaller piece has no direction worth following
REACH = 0.18                     # mm an end is followed on beyond the copper
HIDDEN = 1.3                     # mm a trace may run on under printed text
JOIN = 0.5                       # links less sure than this are shown, but do not join
PLAIN = C.PLAIN                  # how clearly copper shows: under this, expect mistakes


def mm(v):
    return (v + 0.5) / PP - BD.MARGIN


# ------------------------------------------------------------------ spots

class Spot:
    """Something copper can end at. sides: the sides it can be reached from."""

    def __init__(self, name, kind, sides, x, y, w, h, round_=False, ref="", pin="", net=""):
        self.name, self.kind, self.sides = name, kind, sides
        self.x, self.y, self.w, self.h, self.round = x, y, w, h, round_
        self.ref, self.pin, self.net = ref, pin, net
        self.at = {}                              # side -> (x, y) where that side's picture shows it
        self.near = {}                            # side -> (window, distance in mm from its metal)
        self.node = 0

    def place(self, side):
        return self.at.get(side, (self.x, self.y))

    def gap(self, side, x, y):
        """Distance in mm from points to the edge of the spot (negative inside)."""
        cx, cy = self.place(side)
        dx, dy = np.abs(x - cx), np.abs(y - cy)
        if self.round:
            return np.hypot(dx, dy) - self.w / 2
        dx, dy = dx - self.w / 2, dy - self.h / 2
        return np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0)

    def look(self, side, metal, size):
        """Find the spot's own metal in the picture and measure from there how far everything round it is. The
        lists place a spot to about 0.1 mm, and that is as much as the gap between two traces."""
        cx, cy = self.place(side)
        rx, ry = self.w / 2 + 0.62, self.h / 2 + 0.62
        x0, x1 = max(0, int(px(cx - rx))), min(size[1], int(px(cx + rx)) + 2)
        y0, y1 = max(0, int(px(cy - ry))), min(size[0], int(px(cy + ry)) + 2)
        if x1 - x0 < 3 or y1 - y0 < 3:
            return
        win = (slice(y0, y1), slice(x0, x1))
        yy, xx = np.mgrid[y0:y1, x0:x1]
        gap = self.gap(side, mm(xx), mm(yy))
        own = gap <= 0
        if metal is not None:
            lab, n = S.label(metal[win] & (gap <= 0.14))
            if n:
                hit = np.bincount(lab[own], minlength=n + 1)
                hit[0] = 0
                k = int(np.argmax(hit))
                seen = lab == k
                if k and hit[k] > 0.55 * own.sum() and seen.sum() < 1.9 * own.sum():
                    own = seen
        away = np.full(own.shape, 9.0, np.float32)
        away[own] = 0
        grown = own
        for k in range(1, 23):                    # square and cross steps in turn: nearly round
            if k % 5 in (0, 2):
                bigger = S.grow(grown)
            else:
                bigger = grown.copy()
                bigger[1:] |= grown[:-1]
                bigger[:-1] |= grown[1:]
                bigger[:, 1:] |= grown[:, :-1]
                bigger[:, :-1] |= grown[:, 1:]
            away[bigger & ~grown] = k / PP
            grown = bigger
        self.near[side] = (win, away)

    def away(self, side, y, x):
        """Distance in mm from pixels to the spot's metal (9 when far)."""
        win, d = self.near[side]
        y, x = np.asarray(y) - win[0].start, np.asarray(x) - win[1].start
        ok = (y >= 0) & (x >= 0) & (y < d.shape[0]) & (x < d.shape[1])
        out = np.full(y.shape, 9.0)
        out[ok] = d[y[ok], x[ok]]
        return out


def covered(side, x, y, final, boxes):
    """Does a part lie here, so that the board under it cannot be seen?"""
    parts = [(f["x"], f["y"], f["w"] / 2, f["h"] / 2) for f in final if f["side"] == side and f["kind"] not in ("via", "testpad")]
    for b in boxes:
        if (b.get("side") or "top") == side:
            x0, y0, x1, y1 = (float(b[k]) for k in ("x0_mm", "y0_mm", "x1_mm", "y1_mm"))
            parts.append(((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2))
    return any(abs(x - cx) <= w + 0.3 and abs(y - cy) <= h + 0.3 for cx, cy, w, h in parts)


def spots(final=None, known=None, boxes=None):
    """Every spot, from the checked lists. A via goes through the board: one that shows on one side only, with nothing
    lying on the other end, is a mistake on one of the two, and joins nothing to the other side."""
    final = F.apply_review(F.load_auto()) if final is None else final
    known = BD.rows("known-pads.csv") if known is None else known
    boxes = BD.rows("known-parts.csv") + BD.rows("placeholders.csv") if boxes is None else boxes
    out = []
    for p in known:
        x, y, w, h = (float(p[k]) for k in ("x_mm", "y_mm", "w_mm", "h_mm"))
        sides = SIDES if p["side"] == "both" else (p["side"],)
        out.append(Spot("%s pin %s" % (p["ref"], p["pad"]), "pin", sides, x, y, w, h, p["side"] == "both", p["ref"],
                        p["pad"], (p.get("net") or "").strip()))
    where = {f["id"]: f for f in final}
    for v in F.merge_vias(final):
        sides = tuple(side for side in SIDES if v[side] in where or covered(side, v["x"], v["y"], final, boxes))
        s = Spot("via at %.1f, %.1f" % (v["x"], v["y"]), "via", sides, v["x"], v["y"], 0.62, 0.62, True)
        s.at = {side: (where[v[side]]["x"], where[v[side]]["y"]) for side in SIDES if v[side] in where}
        if any(q.kind == "pin" and len(q.sides) == 2 and math.hypot(q.x - s.x, q.y - s.y) < q.w / 2 for q in out):
            continue                              # the pin of a socket, found again as a hole
        out.append(s)
    lists = F.final_lists(final)
    for r in lists["testpads"]:
        out.append(Spot(r["id"], "testpad", (r["side"],), r["x"], r["y"], r["dia"], r["dia"], True, r["id"], "1"))
    part_no = {r["source_id"]: r["id"] for r in lists["parts"]}
    for r in lists["pads"]:
        of = part_no.get(r["of"], "")
        out.append(Spot(r["id"] + (" (%s)" % of if of else ""), "pad", (r["side"],), r["x"], r["y"], r["w"], r["h"], False,
                        r["id"], "1"))
    for r in lists["parts"]:
        x, y, w, h, axis = r["x"], r["y"], r["w"], r["h"], r["axis"]
        if not axis:
            continue
        long_ = w if axis == "x" else h
        end = (long_ - r["middle"]) / 2
        for k, way in ((1, -1), (2, 1)):
            off = way * (long_ - end) / 2
            ex, ey = (x + off, y) if axis == "x" else (x, y + off)
            out.append(Spot("%s end %d" % (r["id"], k), "end", (r["side"],), ex, ey, end if axis == "x" else w,
                            h if axis == "x" else end, False, r["id"], str(k)))
    # the same pad twice: a chip pin from KiCad and the bright metal found there
    pins = [s for s in out if s.kind == "pin"]
    return [s for s in out if s.kind in ("pin", "via") or not any(
        set(s.sides) & set(q.sides) and q.gap(s.sides[0], np.float64(s.x), np.float64(s.y)) < 0 for q in pins)]


# ------------------------------------------------------------------ block edges

def runs(line):
    """(start, end, number) for each stretch of one piece along a line of pixels."""
    change = np.nonzero(np.diff(np.concatenate(([0], line, [0]))))[0]
    return [(int(a), int(b), int(line[a])) for a, b in zip(change[:-1], change[1:]) if line[a] > 0]


def seams():
    """The pixel rows and columns where two blocks meet."""
    return ([int(round(px(BD.STEP * k))) for k in range(1, BD.ROWS)], [int(round(px(BD.STEP * k))) for k in range(1, BD.COLS)])


def join_seams(lab, join):
    """Join pieces across each block edge, one to one, by how much they overlap. The two photos either side of an
    edge can disagree by a fraction of a millimetre; joining only the best overlapping pairs stops a shifted
    trace from being joined to its neighbour. Calls join(a, b, x_px, y_px, sure)."""
    n = 0
    across, down = seams()
    lines = [(lab[r - 2], lab[r + 2], None, r) for r in across] + [(lab[:, c - 2], lab[:, c + 2], c, None) for c in down]
    for la, lb, col, row in lines:
        ra, rb = runs(la), runs(lb)
        pairs = []
        for i, (a0, a1, _) in enumerate(ra):
            for j, (b0, b1, _) in enumerate(rb):
                over = min(a1, b1) - max(a0, b0)
                small = min(a1 - a0, b1 - b0)
                if over > 0 and over >= 0.5 * small:
                    pairs.append((over, over / small, i, j, (max(a0, b0) + min(a1, b1)) // 2))
        used_a, used_b = set(), set()
        for over, share, i, j, mid in sorted(pairs, reverse=True):
            if i in used_a or j in used_b:
                continue
            used_a.add(i)
            used_b.add(j)
            join(ra[i][2], rb[j][2], mid if col is None else col, mid if row is None else row, 0.55 + 0.4 * share)
            n += 1
    return n


# ------------------------------------------------------------------ the model

class Graph:
    def __init__(self):
        self.labels = {}                          # side -> picture of node numbers
        self.total = 0                            # node numbers run from 1 to total
        self.side_of = {}                         # piece -> side
        self.links = {}                           # node -> [(node, kind, sure, x, y, side)]
        self.spots = []
        self.by_node = {}                         # node -> spot
        self.loose = []                           # ends that run into nothing
        self.clear = {}
        self.cuts = []                            # what "open" readings changed
        self.unsolved = []

    def link(self, a, b, kind, sure, x, y, side):
        if kind != "measured" and self.clear.get(side, 9) < PLAIN:      # in poor light nothing the picture shows is sure,
            sure = min(sure, JOIN - 0.05 if kind == "print" else 0.75)   # and what goes on under a letter is only a guess
        if a and b and a != b:
            old = next((k for k in self.links.get(a, ()) if k[0] == b), None)
            if old:                               # seen twice: keep the better one
                if old[2] >= sure:
                    return
                self.unlink(a, b)
            self.links.setdefault(a, []).append((b, kind, sure, x, y, side))
            self.links.setdefault(b, []).append((a, kind, sure, x, y, side))

    def unlink(self, a, b):
        self.links[a] = [k for k in self.links.get(a, ()) if k[0] != b]
        self.links[b] = [k for k in self.links.get(b, ()) if k[0] != a]


_seen = {}                                         # side -> (what it was made from, copper, metal, bare, clear)


def look_at(side):
    """Copper, metal and bare board on one side, and how clear the picture is. Kept until the map or outline changes:
    adding a reading or a via does not change the picture."""
    path, colour = F.map_path(side), K.of_board()
    made_of = [os.stat(p).st_mtime_ns for p in (path, os.path.join(BD.DATA, "outline.csv"))] + [np.round(colour, 5).tolist()]
    if side in _seen and _seen[side][0] == made_of:
        return _seen[side][1:]
    im = C.picture(side, path)
    found, _, s = C.find(im, C.board_area(im.size, BD.rows("outline.csv")), colour)
    metal = ~K.is_mask(np.asarray(im), colour) & ~s.printed
    _seen[side] = (made_of, found, metal, s.bare | metal, s.clear)      # neither can hide a trace a photo should show
    return _seen[side][1:]


def build(final=None, known=None, readings=None):
    g = Graph()
    g.spots = spots(final, known)
    copper, metal, bare = {}, {}, {}
    for side in SIDES:
        copper[side], metal[side], bare[side], g.clear[side] = look_at(side)
    connect(g, copper, metal, bare)
    apply_readings(g, BD.rows("probes.csv") if readings is None else readings)
    return g


def connect(g, copper, metal=None, bare=None):
    """Number the pieces and link them to the spots. Each is a picture per side: copper, True where there is copper;
    metal, where it shows anything but solder mask and print; bare, where it plainly shows bare board or a part, so
    no trace runs on there."""
    uncut, pieces = {}, {}
    for side in SIDES:
        whole = copper[side].copy()
        for s in g.spots:                         # a spot is a node of its own: it never joins two traces unseen
            if side in s.sides:
                s.look(side, metal[side] if metal else None, whole.shape)
                if side in s.near:
                    win, away = s.near[side]
                    whole[win] &= away > 0.03
        cop = whole.copy()                        # each block is a photo of its own: cut, then join (join_seams)
        across, down = seams()
        for r in across:
            cop[r - 1:r + 2] = False
        for c in down:
            cop[:, c - 1:c + 2] = False
        lab, n = S.label(cop)
        size = np.bincount(lab.ravel(), minlength=n + 1)
        keep = size >= 0.012 * PP * PP            # smaller than a tenth of a millimetre square: noise
        keep[0] = False
        renum = np.zeros(n + 1, np.int32)
        renum[keep] = np.arange(1, keep.sum() + 1) + g.total
        pieces[side] = renum[lab]
        for i in range(g.total + 1, g.total + int(keep.sum()) + 1):
            g.side_of[i] = side
        g.total += int(keep.sum())
        uncut[side] = whole
    g.uncut = uncut
    for s in g.spots:
        g.total += 1
        s.node = g.total
        g.by_node[s.node] = s
    for side in SIDES:
        lab = pieces[side].copy()
        for s in sorted(g.spots, key=lambda q: -q.w * q.h):
            if side in s.near:
                win, away = s.near[side]
                lab[win][away <= 0.03] = s.node
        g.labels[side] = lab
        join_seams(pieces[side], lambda a, b, x, y, sure, side=side: g.link(a, b, "edge", sure, mm(x), mm(y), side))
        doubts = _link_touching(g, side, pieces[side])
        ends = _link_ends(g, side, pieces[side], uncut[side], bare[side] if bare else ~uncut[side])
        _settle(g, side, doubts, ends)


def _link_touching(g, side, pieces):
    """Copper that touches a spot without ending there: a ground area, or a trace that runs over the pad. Two
    separate traces keep at least 0.1 mm apart. Also a crumb of trace between two spots, too short to follow."""
    size = np.bincount(pieces.ravel(), minlength=g.total + 1)
    deep = S.depth(pieces > 0, WEAR)
    crumbs, doubts = {}, []
    close = 0.08 - 0.02 * max(0.0, 8 - g.clear.get(side, 9))      # in a poor photo, being close says less
    for s in g.spots:
        if side not in s.near:
            continue
        win, away = s.near[side]
        lab = pieces[win]
        band = (away <= 0.2) & (lab > 0)
        if not band.any():
            continue
        cx, cy = s.place(side)
        yy, xx = np.nonzero(band)
        numbers, gaps, depths = lab[band], away[band], deep[win][band]
        X, Y = mm(xx + win[1].start), mm(yy + win[0].start)
        turn = ((np.degrees(np.arctan2(Y - cy, X - cx)) + 360) // 15).astype(int) % 24
        for i in np.unique(numbers):
            i, own = int(i), numbers == i
            closest = float(gaps[own].min())
            at = own & (gaps <= closest + 0.05)
            x, y = float(X[at].mean()), float(Y[at].mean())
            if size[i] < CRUMB * PP * PP:
                if closest <= 0.13:               # further off it belongs to something else, or is no copper at all
                    crumbs.setdefault(i, []).append((closest, s, x, y))
                continue
            share = len(np.unique(turn[own])) / 24.0               # how much of the way round it is there
            if closest <= 0.105 and share >= 0.35 and depths[own].max() >= 7:
                g.link(s.node, i, "touch", 0.72 + 0.23 * min(1.0, share / 0.6), x, y, side)
            elif closest <= close:
                g.link(s.node, i, "touch", 0.8 if closest <= 0.06 else 0.62, x, y, side)
            elif closest <= 0.105:
                doubts.append((s, i, x, y))
    for i, found in crumbs.items():
        ys, xs = np.nonzero(pieces == i)
        cx, cy = mm(xs.mean()), mm(ys.mean())
        found.sort(key=lambda q: q[0])
        ways = []
        for closest, s, x, y in found:            # the nearest spot, and others only on the other side of the crumb
            way = math.atan2(s.place(side)[1] - cy, s.place(side)[0] - cx)
            if all(math.cos(way - w) < -0.17 for w in ways):
                ways.append(way)
                g.link(s.node, i, "touch", 0.85, x, y, side)


    return doubts


def _settle(g, side, doubts, ends):
    """Copper just too far from a pad to be sure, and not pointing at it. A pad nothing else leads to is joined to a
    trace that ends there, and marked as unsure; anywhere else it stays a doubt that is shown and not joined."""
    for s, i, x, y in doubts:
        stops = any(piece == i and math.hypot(ex - x, ey - y) < 0.35 for piece, ex, ey in ends)
        alone = stops and s.kind != "via" and not any(q[2] >= JOIN and q[5] == side for q in g.links.get(s.node, ()))
        nearest = min((q[0].away(side, *_row(px(y), px(x)))[0], n) for n, q in enumerate(doubts) if q[1] == i)
        g.link(s.node, i, "near", 0.52 if alone and doubts[nearest[1]][0] is s else 0.35, x, y, side)


def _row(y, x):
    return np.array([int(y)]), np.array([int(x)])


def _hidden(bare, y, x, dy, dx, start, stop):
    """True when hardly any bare board shows between two points on a line: print may hide a trace there."""
    steps = np.arange(start, max(start + 1, stop))
    ys = np.clip(np.round(y + dy * steps).astype(int), 0, bare.shape[0] - 1)
    xs = np.clip(np.round(x + dx * steps).astype(int), 0, bare.shape[1] - 1)
    return bare[ys, xs].mean() <= 0.2


def _follow(g, side, pieces, bare, size, here, end):
    """Walk on from a loose end through the bits of copper that show between printed letters, until a trace or a pad
    is reached. Any bare board on the way ends it. True if it got somewhere."""
    y, x, dy, dx, piece, half = end[:6]
    far_ = (half + 1.6 * HIDDEN * PP) / PP
    here = [s for s in here if math.hypot(s.place(side)[0] - mm(x), s.place(side)[1] - mm(y)) < far_ + math.hypot(s.w, s.h) / 2]
    chain, gap, blank, k = [piece], 0, 0, half
    while k < half + 1.6 * HIDDEN * PP and gap <= HIDDEN / 2 * PP:
        v, u = int(round(y + dy * k)), int(round(x + dx * k))
        k += 1
        if not (0 <= v < pieces.shape[0] and 0 <= u < pieces.shape[1]):
            return False
        hit = int(pieces[v, u])
        spot = next((s for s in here if s.away(side, *_row(v, u))[0] <= 0.03), None)
        if hit == chain[-1]:
            gap = blank = 0
            continue
        if hit or spot:
            if gap and blank > 0.2 * gap + 1:
                return False
            chain.append(hit or spot.node)
            if spot or size[hit] >= CRUMB * PP * PP:
                break
            gap = blank = 0
            continue
        gap += 1
        blank += bool(bare[v, u])
    if len(chain) < 2 or not (chain[-1] in g.by_node or size[chain[-1]] >= CRUMB * PP * PP):
        return False
    for a, b in zip(chain, chain[1:]):
        if a != b:
            g.link(a, b, "print", 0.62, mm(u), mm(v), side)
    return True


def _nearby(pieces, path):
    """The piece a line belongs to when the line itself runs along the cut between two blocks."""
    for y, x in path:
        win = pieces[max(0, y - 3):y + 4, max(0, x - 3):x + 4]
        if win.any():
            return int(win[win > 0][0])
    return 0


def _link_ends(g, side, pieces, copper, bare):
    """Follow every loose end on in its own direction and see what it runs into. Returns where each trace ends."""
    free, ends = [], []
    across, down = seams()
    here = [s for s in g.spots if side in s.near]
    cx = np.array([s.place(side)[0] for s in here])
    cy = np.array([s.place(side)[1] for s in here])
    far = np.array([math.hypot(s.w, s.h) / 2 for s in here]) + 1.4
    deep = S.depth(copper, WEAR + 4)
    size = np.bincount(pieces.ravel(), minlength=g.total + 1)
    lines = S.thin(copper, WEAR)
    on = np.where(lines, pieces, 0)               # a slit of a pixel under a printed letter, crossed corner to corner
    for one, two, dy, dx in ((on[:-1, :-1], on[1:, 1:], 0, 0), (on[:-1, 1:], on[1:, :-1], 0, 1)):
        for y, x in np.argwhere((one != two) & (one > 0) & (two > 0)):
            g.link(int(one[y, x]), int(two[y, x]), "print", 0.7, mm(int(x) + dx), mm(int(y) + dy), side)
    t = np.arange(0, int((0.3 + HIDDEN / 2) * PP) + 1)
    for y, x, dy, dx, path in S.line_ends(lines, BACK):
        piece = int(pieces[y, x]) or _nearby(pieces, path)
        if not piece or len(path) < 3 or size[piece] < CRUMB * PP * PP:
            continue
        at_edge = any(abs(y - r) <= 12 for r in across) or any(abs(x - c) <= 12 for c in down)
        d = [int(deep[q]) for q in path]
        half, whole = d[len(d) // 2] - d[0], d[-1] - d[len(d) // 2]
        if len(d) > 9 and (whole >= 3 and d[-1] > 1.5 * max(3, d[0]) or half >= 2 and whole >= 2 and d[-1] >= 7) or d[0] >= WEAR:
            continue                              # the corner of a wide area, not the end of a line
        ex, ey = mm(x), mm(y)
        if len(path) > BACK:
            ends.append((piece, ex, ey))
        found = []
        ys, xs = np.round(y + dy * t).astype(int), np.round(x + dx * t).astype(int)
        for k in np.nonzero(np.hypot(cx - ex, cy - ey) < far)[0] if here else ():
            gaps = here[k].away(side, ys, xs)
            if gaps.min() > 0.08:
                continue
            hit = int(np.argmax(gaps <= 0.08))
            # from the edge of the copper, not from its middle; a trace that comes in at a slant is closer than
            # the way straight ahead
            run = max(0.0, min(hit / PP, float(gaps[0]) + 0.04) - d[0] / PP)
            aim = float(gaps[hit:hit + 8].min())
            if run <= REACH:
                found.append((run + aim, 0.97 - 2.2 * max(0.0, run - 0.06) - 1.5 * aim, int(k), "end"))
            elif run <= HIDDEN / 2 and len(path) >= 5 and _hidden(bare, y, x, dy, dx, d[0], hit) and aim < 0.03:
                found.append((run + aim, 0.62, int(k), "print"))
        found.sort()
        if found:
            cost, sure, k, kind = found[0]
            if len(found) > 1 and found[1][0] - cost < 0.03:       # two pads equally well placed
                sure -= 0.2
            g.link(here[k].node, piece, kind, max(0.3, sure), ex, ey, side)
        elif len(path) >= 5 and max(d) <= 12:
            free.append((y, x, dy, dx, piece, d[0], len(path) > BACK, at_edge))
    # two ends that face each other with no bare board between them: the trace goes on under a printed letter
    pairs = []
    for i, (y, x, dy, dx, piece, half, _, _) in enumerate(free):
        for j in range(i + 1, len(free)):
            v, u, ev, eu, other, half2, _, _ = free[j]
            far_ = math.hypot(v - y, u - x)
            if not 1 < far_ <= HIDDEN * PP + half + half2 or piece == other:
                continue
            wy, wx = (v - y) / far_, (u - x) / far_
            straight = min(dy * wy + dx * wx, -(ev * wy + eu * wx))
            if straight < 0.8:
                continue
            if _hidden(bare, y, x, wy, wx, half, far_ - half2):
                pairs.append((far_ * (2 - straight), i, j, 0.55 + 0.25 * straight - 0.2 * far_ / PP))
    # a stub is a ragged edge of a trace that goes on, not its end: followed, it runs into the trace beside it
    done = {k for k, e in enumerate(free) if e[6] and _follow(g, side, pieces, bare, size, here, e)}
    for _, i, j, sure in sorted(pairs):
        if i not in done and j not in done:
            done |= {i, j}
            a, b = free[i], free[j]
            g.link(a[4], b[4], "print", max(JOIN, sure), mm((a[1] + b[1]) / 2), mm((a[0] + b[0]) / 2), side)
    for k, (y, x, _, _, piece, _, long, at_edge) in enumerate(free):
        ex, ey = mm(x), mm(y)
        if long and not at_edge and k not in done and not any(q[2] >= JOIN and math.hypot(q[3] - ex, q[4] - ey) < 0.35 for q in g.links.get(piece, ())):
            g.loose.append(dict(side=side, x=round(ex, 2), y=round(ey, 2), piece=piece))
    return ends


# ------------------------------------------------------------------ questions

def node_at(g, side, x, y, reach_mm=0.2):
    """The node under a point, or the nearest one within reach_mm (0 if none)."""
    lab = g.labels[side]
    cy, cx = int(px(y)), int(px(x))
    r = int(reach_mm * PP)
    if not (-r <= cy < lab.shape[0] + r and -r <= cx < lab.shape[1] + r):
        return 0
    if 0 <= cy < lab.shape[0] and 0 <= cx < lab.shape[1] and lab[cy, cx]:
        return int(lab[cy, cx])
    y0, x0 = max(0, cy - r), max(0, cx - r)
    win = lab[y0:max(0, cy + r + 1), x0:max(0, cx + r + 1)]
    ys, xs = np.nonzero(win)
    if not ys.size:
        return 0
    d = (ys + y0 - cy) ** 2 + (xs + x0 - cx) ** 2
    k = int(np.argmin(d))
    return int(win[ys[k], xs[k]]) if d[k] <= r * r else 0


def reach(g, start, side=None, least=JOIN):
    """Every node joined to `start`: {node: how sure the best path is}. side: stay on this side."""
    best, todo = {start: 1.0}, [start]
    while todo:
        todo.sort(key=lambda n: best[n])
        a = todo.pop()
        for b, _, sure, _, _, at in g.links.get(a, ()):
            if sure < least or side and at != side:
                continue
            v = min(best[a], sure)
            if v > best.get(b, 0):
                best[b] = v
                if b not in todo:
                    todo.append(b)
    return best


def net_of(g, start, through_vias=True, side=None):
    return set(reach(g, start, None if through_vias else side))


def path(g, a, b):
    """The surest path from a to b: [(from, to, kind, sure, x, y, side)], or None."""
    best, came, todo = {a: 1.0}, {}, [a]
    while todo:
        todo.sort(key=lambda n: best[n])
        n = todo.pop()
        for k in g.links.get(n, ()):
            v = min(best[n], k[2])
            if k[2] >= JOIN and v > best.get(k[0], 0):
                best[k[0]], came[k[0]] = v, (n,) + k
                if k[0] not in todo:
                    todo.append(k[0])
    if b not in best:
        return None
    out = []
    while b != a:
        n, _, kind, sure, x, y, side = came[b]
        out.append((n, b, kind, sure, x, y, side))
        b = n
    return out[::-1]


def neck(g, piece, p, q):
    """The narrowest place of a piece between two points: (width in mm, x, y, pixels of the part round q)."""
    lab = g.labels[g.side_of[piece]]
    ys, xs = np.nonzero(lab == piece)
    y0, x0 = ys.min(), xs.min()
    own = np.zeros((ys.max() - y0 + 3, xs.max() - x0 + 3), bool)
    own[ys - y0 + 1, xs - x0 + 1] = True

    def nearest(mask, at):
        yy, xx = np.nonzero(mask)
        k = int(np.argmin((yy + y0 - 1 - px(at[1])) ** 2 + (xx + x0 - 1 - px(at[0])) ** 2))
        return int(yy[k]), int(xx[k])
    worn, rounds = own, 0
    while True:
        smaller = S.shrink(np.pad(worn, 1), 3)[1:-1, 1:-1]
        lab2, _ = S.label(smaller) if smaller.any() else (None, 0)
        if lab2 is None:
            break
        a, b = lab2[nearest(smaller, p)], lab2[nearest(smaller, q)]
        rounds += 1
        if a != b:
            break
        worn = smaller
        if rounds > 80:
            return None
    if lab2 is None:                              # as wide as it is at its ends: split it half way
        one, two = np.zeros_like(own), np.zeros_like(own)
        one[nearest(own, p)] = two[nearest(own, q)] = True
    else:
        one, two = lab2 == a, lab2 == b
    left = own & ~one & ~two
    meet = []
    while left.any():                             # both parts grow back; where they meet is the neck
        a, b = S.grow(one) & left, S.grow(two) & left
        if not a.any() and not b.any():
            break
        both = a & b
        if both.any():
            meet.append(np.argwhere(both).mean(axis=0))
        one |= a
        two |= b & ~a
        left &= ~(a | b)
    edge = S.grow(one) & two
    if not edge.any():
        return None
    my, mx = np.argwhere(edge).mean(axis=0)
    yy, xx = np.nonzero(two)
    return 2 * rounds / PP, mm(mx + x0 - 1), mm(my + y0 - 1), (yy + y0 - 1, xx + x0 - 1)


# ------------------------------------------------------------------ readings

def ends_of(g, r):
    return [node_at(g, r[k + "_side"], float(r[k + "_x_mm"]), float(r[k + "_y_mm"])) for k in ("a", "b")]


def apply_readings(g, readings):
    """Put multimeter readings into the model: they are facts, the picture is a guess."""
    facts = []
    for r in readings:
        if r.get("result") not in ("connected", "open"):
            continue
        try:
            a, b = ends_of(g, r)
        except (KeyError, ValueError, TypeError):
            continue
        if a and b and a != b:
            facts.append((r, a, b))
    before = {id(r): b in reach(g, a) for r, a, b in facts}
    g.before = {r.get("id"): before[id(r)] for r, a, b in facts}
    for r, a, b in facts:
        if r["result"] == "connected":
            g.link(a, b, "measured", 1.0, float(r["a_x_mm"]), float(r["a_y_mm"]), r["a_side"])
    for r, a, b in facts:
        if r["result"] == "open":
            _separate(g, r)


def _separate(g, r):
    """Cut the least sure place between the two ends of an "open" reading, until they are apart."""
    for _ in range(12):
        a, b = ends_of(g, r)
        way = path(g, a, b) if a and b and a != b else None
        if not way:
            return
        weak = [(k[3], "link", k) for k in way if k[2] != "measured"]
        for one, two in zip(way, way[1:]):        # pieces that are passed through, from one link to the next
            piece = one[1]
            if piece in g.side_of:
                cut = neck(g, piece, one[4:6], two[4:6])
                if cut:
                    weak.append((min(0.98, 0.3 + 5 * cut[0]), "neck", (piece, cut)))      # a bridge is thin, a trace is not
        if not weak:
            break
        sure, what, k = min(weak, key=lambda w: w[0])
        note = dict(id=r.get("id"), sure=round(sure, 2))
        if what == "link":
            g.unlink(k[0], k[1])
            note.update(side=k[6], x=round(k[4], 2), y=round(k[5], 2), kind=k[2])
        else:
            piece, (width, x, y, part) = k
            _split(g, piece, part)
            note.update(side=g.side_of[piece], x=round(x, 2), y=round(y, 2), kind="neck", width_mm=round(width, 2))
        g.cuts.append(note)
    a, b = ends_of(g, r)
    if a and b and (a == b or path(g, a, b)):
        g.unsolved.append(r.get("id"))


def _split(g, piece, part):
    """Give a part of a piece a number of its own and move the links that touch it."""
    side = g.side_of[piece]
    lab = g.labels[side]
    g.total += 1
    new = g.total
    g.side_of[new] = side
    lab[part] = new
    old = np.argwhere(lab == piece)
    own = np.stack(part, axis=1)
    for k in list(g.links.get(piece, ())):
        at = np.array([px(k[4]), px(k[3])])
        near_old = ((old - at) ** 2).sum(axis=1).min() if len(old) else 1e18
        if ((own - at) ** 2).sum(axis=1).min() < near_old:
            g.unlink(piece, k[0])
            g.link(new, *k)


# ------------------------------------------------------------------ for the editor

def overlay(lab, nodes, colour):
    """A see-through picture of the given nodes, as a data address the page can show."""
    lut = np.zeros(int(lab.max()) + 1, bool)
    lut[[n for n in nodes if n < len(lut)]] = True
    mask = S.grow(lut[lab])
    if not mask.any():
        return ""
    rgba = np.zeros(mask.shape + (4,), np.uint8)
    rgba[mask] = colour
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, format="PNG", compress_level=3)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def in_order(name):
    """Sorts "U3 pin 10" after "U3 pin 9"."""
    ref, _, pin = name.partition(" pin ")
    return ref, int(pin) if pin.isdigit() else 0, name


def trace(g, side, x, y, through_vias=True):
    """The copper joined to a point, for the editor."""
    start = node_at(g, side, x, y)
    if not start:
        return dict(ok=False, reason="No copper found at that spot.")
    got = reach(g, start, None if through_vias else side)
    seen = [g.by_node[n] for n in got if n in g.by_node]
    weak = None
    for n, sure in got.items():
        for k in g.links.get(n, ()):
            if k[0] in got and JOIN <= k[2] < 0.75 and abs(k[2] - sure) < 1e-9 and (weak is None or k[2] < weak["sure"]):
                weak = dict(sure=round(k[2], 2), x=round(k[3], 2), y=round(k[4], 2), side=k[5], kind=k[1])
    out = dict(ok=True, pieces=sum(n in g.side_of for n in got), vias=sum(s.kind == "via" for s in seen),
               pads=sorted((s.name for s in seen if s.kind != "via"), key=in_order), weakest=weak,
               sure={s.name: round(got[s.node], 2) for s in seen if s.kind != "via"},
               nets=sorted({s.net for s in seen if s.net}),
               loose=[k for k in g.loose if k["piece"] in got])
    for s in SIDES:
        out[s] = overlay(g.labels[s], got, (255, 40, 200, 200))
    return out


def doubts(g):
    """Copper so close to a spot that it may touch it, while the picture cannot say: worth a look or a reading."""
    out = []

    def pads(node):
        names = sorted({g.by_node[n].name for n in reach(g, node) if n in g.by_node and g.by_node[n].kind != "via"}, key=in_order)
        return names[:3]
    for a, links in g.links.items():              # each one once, from its first end
        for b, kind, sure, x, y, side in links:
            if kind == "print" and sure < JOIN and a < b and b not in reach(g, a):
                out.append(dict(side=side, x=round(x, 2), y=round(y, 2), text="A trace may go on under the print here, from %s to %s. "
                                "Measure between the two." % tuple(", ".join(pads(n)) or "a loose piece" for n in (a, b))))
    for s in g.spots:
        for piece, kind, sure, x, y, side in g.links.get(s.node, ()):
            if kind != "print" and sure < JOIN and piece not in reach(g, s.node):
                others = pads(piece)
                out.append(dict(side=side, x=round(x, 2), y=round(y, 2), text="%s may touch the trace beside it%s. The gap is too "
                                "small to tell: look, or measure." % (s.name, " (%s)" % ", ".join(others) if others else "")))
    told = {(d["x"], d["y"]) for d in out}
    vias = [s for s in g.spots if s.kind == "via"]
    for s in g.spots:                             # a trace shorter than the gap beside a pad cannot be seen
        if s.kind == "via" or any(q[2] >= JOIN for q in g.links.get(s.node, ())) or any(math.hypot(x - s.x, y - s.y) < 1 for x, y in told):
            continue
        side = s.sides[0]
        near = min(((float(s.gap(side, np.float64(v.place(side)[0]), np.float64(v.place(side)[1]))) - v.w / 2, v.name) for v in vias
                    if side in v.sides), default=(9, ""))
        out.append(dict(side=side, x=round(s.x, 2), y=round(s.y, 2), text="Nothing was found that leads to %s.%s" % (
            s.name, " The %s is only %.2f mm away: measure between the two." % (near[1], max(0, near[0])) if near[0] < 0.4 else "")))
    return out


def check_probes(g, probes):
    """Compare multimeter readings with what the picture alone suggests, one line per reading."""
    out, agree, disagree, unknown = [], 0, 0, 0
    for p in probes:
        if p.get("result") not in ("connected", "open"):
            continue
        if p.get("id") not in g.before:
            status = "no copper found in the picture at one end"
            unknown += 1
        else:
            joined = g.before[p["id"]]
            ok = joined == (p["result"] == "connected")
            agree += ok
            disagree += not ok
            cuts = [c for c in g.cuts if c["id"] == p["id"]]
            if ok:
                status = "agrees"
            elif not joined:
                status = "the picture did not join them: joined now"
            elif p["id"] in g.unsolved:
                status = "the picture joins them, and so does another reading: check both"
            elif cuts:
                status = "the picture joined them: cut at " + " and ".join("%.1f, %.1f (%s)" % (c["x"], c["y"], c["side"]) for c in cuts)
            else:
                status = "the picture joined them: already cut by another reading"
        out.append(dict(id=p.get("id"), a=p.get("a_label"), b=p.get("b_label"), result=p["result"], status=status))
    return dict(ok=True, agree=agree, disagree=disagree, unknown=unknown, readings=out)


def probe_plan(g, pins, from_ref, to_ref):
    """For each pin of from_ref: the pins of to_ref the picture puts on the same copper, surest first."""
    by_name = {s.name: s for s in g.spots}
    plan = []
    for p in sorted((q for q in pins if q["ref"] == from_ref), key=lambda q: in_order("%s pin %s" % (q["ref"], q["pad"]))):
        s = by_name.get("%s pin %s" % (p["ref"], p["pad"]))
        hits = []
        if s:
            got = reach(g, s.node)
            hits = sorted(((-round(v, 2), in_order(g.by_node[n].name), g.by_node[n].pin) for n, v in got.items()
                           if n in g.by_node and g.by_node[n].kind == "pin" and g.by_node[n].ref == to_ref and n != s.node))
        plan.append(dict(pin=p["pad"], side="top" if p["side"] == "both" else p["side"], x=float(p["x_mm"]), y=float(p["y_mm"]),
                         suggested=[h[2] for h in hits], sure=[-h[0] for h in hits]))
    return dict(ok=True, plan=plan)


def nets(g):
    """Every group of joined spots: [{"names": [...], "sure": weakest needed link, "known": [...], "spots": [...]}]."""
    left, out = {s.node for s in g.spots}, []
    for s in g.spots:
        if s.node not in left:
            continue
        got = reach(g, s.node)
        members = [g.by_node[n] for n in got if n in g.by_node]
        left -= {m.node for m in members}
        ends = [m for m in members if m.kind != "via"]
        out.append(dict(spots=members, names=sorted((m.name for m in ends), key=in_order), sure=min(got.values()),
                        known=sorted({m.net for m in members if m.net}), nodes=set(got)))
    out.sort(key=lambda n: (-len(n["names"]), n["names"][:1]))
    return out


def self_check(g):
    """Compare the result with the nets you already know (the net column of known-pads.csv): each known net should
    be one piece, and two known nets should not be joined. Returns None when fewer than two nets are named. Groups
    that export_kicad.py named after readings (MEAS1, ...) are left out: they fit because they were measured."""
    known = {}
    for s in g.spots:
        if s.net and not re.fullmatch(r"MEAS\d+", s.net):
            known.setdefault(s.net, []).append(s)
    if len(known) < 2:
        return None
    groups = {n: k for k, net in enumerate(nets(g)) for n in net["nodes"]}
    split, mixed = {}, []
    for net, members in known.items():
        split[net] = (max(sum(groups[m.node] == groups[o.node] for o in members) for m in members), len(members))
    names = sorted(known)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if {groups[m.node] for m in known[a]} & {groups[m.node] for m in known[b]}:
                mixed.append((a, b))
    whole = all(a == b for a, b in split.values())
    return dict(split=split, mixed=mixed, verdict="failed" if mixed else "passed" if whole else "incomplete")


if __name__ == "__main__":
    import time
    t0 = time.time()
    G = build()
    print("built in %.0f s: %d pieces of copper, %d spots, %d loose ends" % (time.time() - t0, len(G.side_of), len(G.spots), len(G.loose)))
    print("self-check:", self_check(G) or "not possible (name two or more nets in data/known-pads.csv)")
