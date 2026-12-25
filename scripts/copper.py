"""Tell copper from bare board under the solder mask, on one side's block map.

Copper under the mask is a little lighter than bare board. The light in a photo changes more than that from
one end of the board to the other, so a fixed limit cannot work, and neither can a limit for each small area:
an area that is all bare board has no two groups to split, only noise.

What gives copper away is its edge: from bare board to copper the brightness makes a step within a tenth of a
millimetre, while the glow of a lamp rises slowly. by_steps() finds those steps, block by block since each block
comes from its own photo, and says which side of each step is the copper. An area without any step takes its class
from its rim, or from the block next door.

Where that gives no answer a rougher way does: the light is fitted as a smooth surface over the board with a small
correction for each block, and copper as a fixed step above it.

Printed text over a trace hides it: such thin gaps are filled from what is on both sides of them.

Needs Pillow and numpy.
"""

import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import colour as K  # noqa: E402
import shapes as S  # noqa: E402

PP = 40.0                        # pixels per mm used here
RIM = 11                         # pixels this close to pads, holes and print are sorted last
PLAIN = 7.0                      # how clearly copper shows on a side (steps per noise): under this the light is poor
MIRROR = 24                      # pixels
UNKNOWN = -0.1                   # a score that is neither copper nor plainly bare board
CLEAR = 0.80                     # how well two groups must split: pure noise reaches 0.64


def px(v):
    return (v + BD.MARGIN) * PP


def otsu(vals):
    """Best place to split into two groups, and how well they split: 0 to 1, where noise alone gives 0.64."""
    hist, edges = np.histogram(vals, bins=64)
    p = hist / max(1, hist.sum())
    mids = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(p)
    m = np.cumsum(p * mids)
    mt = m[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        sb = (mt * w0 - m) ** 2 / (w0 * (1 - w0))
    sb[~np.isfinite(sb)] = 0
    k = int(np.argmax(sb))
    var = float(((mids - mt) ** 2 * p).sum())
    return edges[k + 1], (sb[k] / var if var > 0 else 0.0)


def surface(x, y, order):
    """The terms of a smooth surface in x and y (both about -1 to 1)."""
    return np.stack([x ** i * y ** j for i in range(order + 1) for j in range(order + 1 - i)], axis=-1)


class Side:
    """The light, the step to copper, and a score for each pixel: -1 bare board, +1 copper."""

    def __init__(self, rgb, mask, inside):
        """rgb: the map at PP pixels per mm. mask: pixels with the mask's colour. inside: the board."""
        self.why = ""
        H, W = mask.shape
        logs = np.log(np.asarray(rgb, np.float32) + 6.0)
        good = S.shrink(mask & inside, 5)
        yy, xx = np.mgrid[0:H, 0:W]
        t = 4                                             # every 4th pixel is enough for the fits
        pick = np.zeros_like(good)
        pick[::t, ::t] = True
        pick &= good
        py, pxs = np.nonzero(pick)
        v = logs[py, pxs]
        gx, gy = (pxs / W * 2 - 1).astype(np.float32), (py / H * 2 - 1).astype(np.float32)
        step, start = self._start(v, pxs, py)
        self.step = step
        if step is None:
            self.why = "copper and bare board look the same here"
            self.score = np.full((H, W), -1.0, np.float32)
            self.clear = 0.0
            return
        A = surface(gx, gy, 3)
        label = start                                     # nan where it is neither
        for _ in range(4):
            use = np.isfinite(label)
            beta = np.linalg.lstsq(A[use], v[use] - label[use, None] * step, rcond=None)[0]
            res = v - A @ beta
            label, step, w, cut = self._sort(res, step)
        self.step = step
        # each block has a little light of its own
        block = (np.minimum(BD.COLS - 1, np.maximum(0, (pxs / PP - BD.MARGIN) // BD.STEP)).astype(int)
                 + BD.COLS * np.minimum(BD.ROWS - 1, np.maximum(0, (py / PP - BD.MARGIN) // BD.STEP)).astype(int))
        own = np.zeros((BD.COLS * BD.ROWS, 6, 3), np.float32)
        cx = ((pxs / PP - BD.MARGIN) % BD.STEP) / BD.STEP * 2 - 1
        cy = ((py / PP - BD.MARGIN) % BD.STEP) / BD.STEP * 2 - 1
        B = surface(cx.astype(np.float32), cy.astype(np.float32), 2)
        for _ in range(4):
            for k in range(len(own)):
                at = (block == k) & np.isfinite(label)
                n = int(at.sum())
                if n < 200:
                    continue
                want = res[at] - label[at, None] * step
                M = B[at].T @ B[at] + np.eye(6) * n * 0.05       # held back: it may not swallow a whole step
                own[k] = np.linalg.solve(M, B[at].T @ want)
            left = res - np.einsum("ij,ijk->ik", B, own[block])
            label, step, w, cut = self._sort(left, step)
        self.step = step
        sure = np.isfinite(label)
        noise = (left[sure] - label[sure, None] * step) @ w
        self.clear = float((step @ w) / (noise.std() + 1e-9))     # steps per noise: over 4 is plain to see

        # every pixel: the light is worked out at every 8th one and drawn smoothly in between, block by block
        score = np.full((H, W), -1.0, np.float32)
        lines = [[int(round(px(BD.STEP * i))) for i in range(1, n)] for n in (BD.COLS, BD.ROWS)]
        xs, ys = [0] + lines[0] + [W], [0] + lines[1] + [H]
        for r in range(BD.ROWS):
            for c in range(BD.COLS):
                x0, x1, y0, y1 = xs[c], xs[c + 1], ys[r], ys[r + 1]
                nx, ny = max(2, (x1 - x0) // 8 + 1), max(2, (y1 - y0) // 8 + 1)
                X, Y = np.meshgrid((np.arange(nx) + 0.5) * (x1 - x0) / nx + x0, (np.arange(ny) + 0.5) * (y1 - y0) / ny + y0)
                light = surface(X / W * 2 - 1, Y / H * 2 - 1, 3) @ beta
                U = ((X / PP - BD.MARGIN) / BD.STEP - c) * 2 - 1
                V = ((Y / PP - BD.MARGIN) / BD.STEP - r) * 2 - 1
                light = (light + surface(U, V, 2) @ own[c + BD.COLS * r]) @ w
                light = np.asarray(Image.fromarray(light.astype(np.float32)).resize((x1 - x0, y1 - y0), Image.BILINEAR))
                score[y0:y1, x0:x1] = (logs[y0:y1, x0:x1] @ w.astype(np.float32) - light - cut) / (step @ w / 2)
        ok = S.shrink(mask & inside, RIM)
        light = _calm(logs @ w.astype(np.float32))
        own_say = np.zeros((H, W), np.float32)
        for y0, y1 in zip(ys, ys[1:]):                    # block by block: the next one is another photo in other light
            for x0, x1 in zip(xs, xs[1:]):
                at = slice(y0 + 2 * (y0 > 0), y1 - 2 * (y1 < H)), slice(x0 + 2 * (x0 > 0), x1 - 2 * (x1 < W))
                # mirrored at the line to the next block: a trace in a narrow strip beside it is long enough to be seen
                more = [(0 if q[0] == 0 else MIRROR, 0 if q[1] == end else MIRROR) for q, end in (((y0, y1), H), ((x0, x1), W))]
                got = by_steps(*(np.pad(q[at], more, mode="reflect") for q in (light, ok)), float(step @ w),
                               np.pad((mask & inside)[at], more, mode="reflect"), careful=self.clear < PLAIN)
                own_say[at] = got[more[0][0]:got.shape[0] - more[0][1], more[1][0]:got.shape[1] - more[1][1]]
        self._ask_next_door(own_say, ok, lines)
        rough = np.clip(score, -3, 3)
        if self.clear < PLAIN:                            # in poor light brightness alone proves nothing: neither one nor the other
            rough = np.minimum(rough, UNKNOWN)
        self.score = np.where(own_say != 0, own_say, rough)

    @staticmethod
    def _ask_next_door(say, ok, lines):
        """An area without a step of its own goes on in the next block: take what is known there."""
        open_ = ok & (say == 0)
        for x in lines[0]:
            open_[:, x - 3:x + 3] = False
        for y in lines[1]:
            open_[y - 3:y + 3] = False
        number, n = S.label(open_)
        for _ in range(3):
            votes, voters = np.zeros(n + 1), np.zeros(n + 1)
            pairs = [(np.s_[:, x + a], np.s_[:, x + b]) for x in lines[0] for a, b in ((-6, 5), (5, -6))]
            pairs += [(np.s_[y + a], np.s_[y + b]) for y in lines[1] for a, b in ((-6, 5), (5, -6))]
            for here, there in pairs:
                k, t = number[here], np.sign(say[there])
                hit = (k > 0) & (t != 0)
                votes += np.bincount(k[hit], t[hit], n + 1)
                voters += np.bincount(k[hit], minlength=n + 1)
            found = np.where((voters >= 20) & (np.abs(votes) > 0.6 * voters), np.sign(votes), 0)
            if not found.any():
                return
            at = (number > 0) & (say == 0)
            say[at] = 0.6 * found[number[at]]

    @staticmethod
    def _start(v, x, y):
        """The step from bare board to copper, and a first guess for each pixel.

        Areas that plainly hold both groups give the step and the light there. The light then spreads from area to
        area: one that holds a single group is bare board if its brightness goes on from its neighbours, and copper
        if it lies a step higher."""
        lum = v.mean(axis=1)
        cell = int(4 * PP)
        key = (y // cell) * 100000 + x // cell
        order = np.argsort(key, kind="stable")
        areas = {}
        for part in np.split(order, np.nonzero(np.diff(key[order]))[0] + 1):
            if len(part) >= 150:
                areas[int(y[part[0]] // cell), int(x[part[0]] // cell)] = part
        light, steps = {}, []
        for at, part in areas.items():
            cut, apart = otsu(lum[part])
            up = lum[part] > cut
            if apart >= CLEAR and 0.03 < up.mean() < 0.97:
                low, high = (np.median(v[part][k], axis=0) for k in (~up, up))
                if (np.exp(high) - np.exp(low)).max() < 3:    # a calm area with two or three values: not copper and bare board
                    continue
                light[at] = low
                steps.append(high - low)
        if not steps:
            return None, None
        step = np.median(np.array(steps), axis=0)
        unit = step / (step @ step)
        left = {at for at in areas if at not in light}
        while left:
            best = None
            for at in left:
                near = [light[at[0] + i, at[1] + j] for i in (-1, 0, 1) for j in (-1, 0, 1) if (at[0] + i, at[1] + j) in light]
                if near and (best is None or len(near) > best[0]):
                    best = (len(near), at, np.mean(near, axis=0))
            if best is None:
                break
            _, at, here = best
            middle = np.median(v[areas[at]], axis=0)
            light[at] = middle - step if (middle - here) @ unit > 0.5 else middle
            left.discard(at)
        marks = np.full(len(v), np.nan, np.float32)
        for at, base in light.items():
            marks[areas[at]] = (v[areas[at]] - base) @ unit > 0.5
        return step, marks

    @staticmethod
    def _sort(res, step):
        """Sort pixels into copper and bare, leave out what is neither, and measure the step again."""
        bare = res @ step / (step @ step) < 0.5
        spread = np.cov((res - np.where(bare, 0, 1)[:, None] * step).T) + np.eye(3) * 1e-5
        w = np.linalg.solve(spread, step)
        s = res @ w / (step @ w)                          # 0 bare, 1 copper
        label = (s > 0.5).astype(np.float32)
        odd = np.minimum(np.abs(s), np.abs(s - 1)) > 0.45
        label[odd] = np.nan
        up, low = label == 1, label == 0
        if up.sum() > 50 and low.sum() > 50:
            new = np.median(res[up], axis=0) - np.median(res[low], axis=0)
            if 0.8 < (new @ step) / (step @ step) < 1.25:
                step = new
        return label, step, w, (step @ w) / 2 + np.median(res[low] @ w if low.any() else 0)


def _most(a, r):
    """The highest value within r pixels, sideways and up and down."""
    for axis in (0, 1):
        out = a.copy()
        for k in range(1, r + 1):
            for one, two in (((slice(k, None)), slice(None, -k)), (slice(None, -k), slice(k, None))):
                to, src = ((one, slice(None)), (two, slice(None))) if axis == 0 else ((slice(None), one), (slice(None), two))
                np.maximum(out[to], a[src], out=out[to])
        a = out
    return a


def _noise(rise, ok):
    """How far noise alone reaches, from the calmest fifth of each 5 mm square: dark corners are noisier."""
    H, W = rise.shape
    ny, nx = max(1, round(H / PP / 5)), max(1, round(W / PP / 5))
    grid = np.full((ny, nx), np.nan)
    for r in range(ny):
        for c in range(nx):
            at = slice(r * H // ny, (r + 1) * H // ny, 3), slice(c * W // nx, (c + 1) * W // nx, 3)
            vals = rise[at][ok[at]]
            if len(vals) > 400:
                grid[r, c] = np.percentile(vals, 20)
    whole = float(np.percentile(rise[ok], 20))
    grid = np.where(np.isfinite(grid), np.clip(grid, 0.5 * whole, 2.5 * whole), whole)
    return np.asarray(Image.fromarray(grid.astype(np.float32)).resize((W, H), Image.BILINEAR))


def _spread(a, r):
    """Blur over about 2r pixels each way. A wide blur is worked out on every 2nd pixel, a narrow one on all of them."""
    H, W = a.shape
    k = 2 if r >= 32 else 1
    h, w = (H + k - 1) // k, (W + k - 1) // k
    a = a.astype(np.float32)
    if k > 1:
        a = np.pad(a, ((0, k * h - H), (0, k * w - W)), mode="edge").reshape(h, k, w, k).mean(axis=(1, 3))
    n = 2 * (r // k) + 1
    for axis in (0, 1, 0, 1):
        c = np.cumsum(np.pad(a.astype(np.float64), [(n // 2 + 1, n // 2) if q == axis else (0, 0) for q in (0, 1)]), axis=axis)
        a = (c[n:] - c[:-n] if axis == 0 else c[:, n:] - c[:, :-n]) / n
    if k == 1:
        return a.astype(np.float32)
    return np.asarray(Image.fromarray(a.astype(np.float32)).resize((k * w, k * h), Image.BILINEAR))[:H, :W]


def by_steps(u, ok, step, rest=None, careful=False):
    """Sort by the steps between copper and bare board, whatever the light does: a lamp makes a smooth glow, copper a
    sharp step. u: brightness, ok: pixels to look at, rest: more pixels, too close to pads or print to trust a step
    there. Returns a score from -1 to 1, 0 where nothing can be said. careful: the light is poor, so guess only right
    beside what is known."""
    if not ok.any():
        return np.zeros(u.shape, np.float32)
    r = int(0.15 * PP)
    low = np.float32(-1e6)
    for _ in range(4):
        top, bottom = _most(np.where(ok, u, low), r), -_most(np.where(ok, -u, low), r)
        rise = np.where(ok, top - bottom, 0)
        noise = 1.8 * _noise(rise, ok)
        if np.percentile(noise[ok], 90) < 0.55 * step:
            break
        u = _calm(u)
    near = rise > np.clip(noise, 0.35 * step, 0.7 * step)  # a step runs through here: which side of it is this?
    number, n = S.label(near)
    size = np.bincount(number.ravel(), minlength=n + 1)
    speck = near & (size[number] <= 2 * (2 * r + 1) ** 2)  # noise, or a trace in a narrow strip: the light decides
    near &= ~speck
    score = np.where(near, (u - (top + bottom) / 2) / np.maximum(rise / 2, 1e-6), 0).astype(np.float32)
    # the calm areas in between are all copper or all bare: ask the pixels at their rim
    number, n = S.label(ok & ~near & ~speck)
    say = np.zeros(n + 1)
    # holes, pads and the board's own edge have a rim of shade or shine: ask further away from them first
    for clear in (S.shrink(ok, 2 * int(0.4 * PP) + 1), ok):
        votes, voters = np.zeros(n + 1), np.zeros(n + 1)
        ask = near & clear
        for one, two in ((np.s_[:, :-1], np.s_[:, 1:]), (np.s_[:-1], np.s_[1:])):
            for calm, rim in ((one, two), (two, one)):
                hit = (number[calm] > 0) & ask[rim]
                k = number[calm][hit]
                votes += np.bincount(k, np.sign(score[rim][hit]), n + 1)
                voters += np.bincount(k, minlength=n + 1)
        found = np.where(voters >= 12, votes / np.maximum(voters, 1), 0)
        found[np.abs(found) < 0.5] = 0                    # the rim does not agree
        say = np.where(say != 0, say, found)
    say[0] = 0
    score = np.where(near, score, np.sign(say)[number]).astype(np.float32)
    if rest is None or not (near.any() and score.any()):
        return score
    # the rest: compare with the light and the step just beside it
    known = score != 0
    w = _spread(near, 40) + 1e-9
    tall = np.where(w > 1e-4, _spread(np.where(near, rise, 0), 40) / w, step)
    light = np.where(known, u - (score > 0) * tall, 0)
    for r in (12,) if careful else (12, 36, 90):                                # and a little further away where nothing beside it is known
        w = _spread(known, r)
        guess = np.clip(((u - _spread(light, r) / np.maximum(w, 1e-9)) / np.maximum(tall, 1e-6) - 0.5) * 2, -1, 1)
        score = np.where(rest & (score == 0) & (w > 0.03), guess, score)
    return score.astype(np.float32)


def picture(side, map_path):
    """The block map of one side at PP pixels per mm, lightly smoothed. Each block by itself: smoothing across the line
    between two photos would mix their light there."""
    full = Image.open(map_path).convert("RGB")
    W = int(round(BD.MAP_W_MM * PP))
    H = int(round(W * full.height / full.width))
    out, scale = Image.new("RGB", (W, H)), full.width / W
    xs, ys = ([0] + [int(round(px(BD.STEP * i))) for i in range(1, n)] + [end] for n, end in ((BD.COLS, W), (BD.ROWS, H)))
    for y0, y1 in zip(ys, ys[1:]):
        for x0, x1 in zip(xs, xs[1:]):
            part = full.crop([int(round(v * scale)) for v in (x0, y0, x1, y1)])
            out.paste(part.resize((x1 - x0, y1 - y0), Image.LANCZOS).filter(ImageFilter.BoxBlur(1)), (x0, y0))
    return out


def board_area(size, outline):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([(px(float(r["x_mm"])), px(float(r["y_mm"]))) for r in outline], fill=255)
    return np.asarray(m) > 0


def _calm(a):
    """The mean of each pixel and its eight neighbours."""
    p = np.pad(a, 1, mode="edge")
    p = p[:-2] + p[1:-1] + p[2:]
    return (p[:, :-2] + p[:, 1:-1] + p[:, 2:]) / 9


def print_gaps(rgb, mask, inside):
    """Printed text and lines: light, without colour, and thin."""
    rgb = np.asarray(rgb, np.float32)
    top, low = rgb.max(axis=-1), rgb.min(axis=-1)
    other = inside & ~mask
    pale = other & (top > 90) & (top - low < 0.28 * top)
    k = 2 * int(0.19 * PP) + 1
    thick = S.grow(S.shrink(pale, k), k + 2)                # what survives being shrunk is a pad or a part
    return S.grow(pale & ~thick, 7) & ~S.grow(thick, 3) & inside      # with its soft edge, which looks like copper


def find(rgb, inside, colour):
    """Copper under the mask on one side: (copper, score, Side). Side.printed and Side.bare are the pixels hidden by
    printed text and the ones that are plainly bare board."""
    a = np.asarray(rgb)
    inside = S.shrink(inside, 2 * int(0.12 * PP) + 1)      # the cut edge is lighter and is not copper
    mask = ~S.open_(~K.is_mask(a, colour), 3)              # a single odd pixel is noise
    s = Side(a, mask, inside)
    score = _calm(s.score)
    copper = mask & inside & (score > 0)
    gaps = print_gaps(a, mask, inside)
    s.printed = gaps
    s.bare = mask & inside & (score < -0.2) & ~gaps
    copper &= ~gaps
    bare = mask & inside & ~copper & ~gaps
    left = gaps.copy()
    for _ in range(int(0.3 * PP)):                       # from both sides at once; the first to arrive has it
        if not left.any():
            break
        c, b = S.grow(copper) & left, S.grow(bare) & left
        bare |= b                                         # where both arrive it stays open: a gap is easier to
        copper |= c & ~b                                  # see and to mend than two traces melted together
        left &= ~(c | b)
    copper = S.grow(S.shrink(copper))                       # cut hair-thin bridges
    return copper, score, s
