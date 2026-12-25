"""Small picture tools shared by the detectors: growing and shrinking areas, and numbering them.

Needs numpy only.
"""

import math

import numpy as np


def _count(a, k):
    """How many pixels are set in the k x k square round each pixel (outside the picture counts as clear)."""
    r = k // 2
    c = np.pad(a.astype(np.int32), ((r + 1, r), (r + 1, r)))
    c = np.cumsum(np.cumsum(c, axis=0), axis=1)
    return c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]


def grow(a, k=3):
    """Set every pixel that has a set one in the k x k square round it (k odd)."""
    if k == 3:
        b = a.copy()
        b[1:] |= a[:-1]
        b[:-1] |= a[1:]
        c = b.copy()
        c[:, 1:] |= b[:, :-1]
        c[:, :-1] |= b[:, 1:]
        return c
    return _count(a, k) > 0


def shrink(a, k=3):
    """Keep only pixels whose whole k x k square is set. The edge of the picture does not count against it."""
    return ~grow(~a, k)


def close(a, k):
    return shrink(grow(a, k), k)


def open_(a, k):
    return grow(shrink(a, k), k)


def label(mask):
    """Number the areas of touching pixels (4 neighbours). Returns (numbers, how many)."""
    H, W = mask.shape
    parent = [0]
    runs = []                     # (y, x0, x1, id)
    prev = []
    for y in range(H):
        row = mask[y]
        if not row.any():
            prev = []
            continue
        d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        cur = []
        j = 0
        for s, e in zip(starts.tolist(), ends.tolist()):
            lab = 0
            while j < len(prev) and prev[j][1] <= s:
                j += 1
            k = j
            while k < len(prev) and prev[k][0] < e:
                r = prev[k][2]
                while parent[r] != r:
                    parent[r] = parent[parent[r]]
                    r = parent[r]
                if lab == 0:
                    lab = r
                elif r != lab:
                    parent[max(r, lab)] = min(r, lab)
                    lab = min(r, lab)
                k += 1
            if lab == 0:
                lab = len(parent)
                parent.append(lab)
            cur.append((s, e, lab))
            runs.append((y, s, e, lab))
        prev = cur
    remap = {}
    out = np.zeros((H, W), np.int32)
    for y, s, e, lab in runs:
        while parent[lab] != lab:
            lab = parent[lab]
        if lab not in remap:
            remap[lab] = len(remap) + 1
        out[y, s:e] = remap[lab]
    return out, len(remap)


def stats(labels, n):
    """Size, middle and box of each numbered area."""
    ys, xs = np.nonzero(labels)
    lab = labels[ys, xs]
    area = np.bincount(lab, minlength=n + 1).astype(float)
    cx = np.bincount(lab, xs, n + 1) / np.maximum(area, 1)
    cy = np.bincount(lab, ys, n + 1) / np.maximum(area, 1)
    x0 = np.full(n + 1, 10 ** 9)
    y0 = np.full(n + 1, 10 ** 9)
    x1 = np.zeros(n + 1, int)
    y1 = np.zeros(n + 1, int)
    np.minimum.at(x0, lab, xs)
    np.minimum.at(y0, lab, ys)
    np.maximum.at(x1, lab, xs)
    np.maximum.at(y1, lab, ys)
    return dict(area=area, cx=cx, cy=cy, x0=x0, y0=y0, x1=x1, y1=y1, ys=ys, xs=xs, lab=lab)


def disc(r_out, r_in=0.0):
    """A round (or ring-shaped) kernel that adds up to 1."""
    n = int(math.ceil(r_out))
    y, x = np.mgrid[-n:n + 1, -n:n + 1]
    d = np.hypot(x, y)
    k = ((d <= r_out) & (d >= r_in)).astype(float)
    return k / k.sum()


def fast_len(n):
    """Smallest size >= n whose only prime factors are 2, 3 and 5 (keeps the FFT fast)."""
    while True:
        m = n
        for f in (2, 3, 5):
            while m % f == 0:
                m //= f
        if m == 1:
            return n
        n += 1


class Smooth:
    """Weighted means of one picture with many small kernels: the picture is transformed only once."""

    def __init__(self, a, largest):
        """largest: size in pixels of the largest kernel that will be used."""
        self.shape = a.shape
        self.size = (fast_len(a.shape[0] + largest), fast_len(a.shape[1] + largest))
        self.f = np.fft.rfft2(np.asarray(a, np.float32), self.size)

    def __call__(self, k):
        out = np.fft.irfft2(self.f * np.conj(np.fft.rfft2(np.asarray(k, np.float32), self.size)), self.size)
        out = np.roll(out, (k.shape[0] // 2, k.shape[1] // 2), axis=(0, 1))
        return out[:self.shape[0], :self.shape[1]]


def conv(a, k):
    """Same-size weighted mean of picture a with one small kernel k."""
    return Smooth(a, max(k.shape))(k)


def peaks(score, thr, radius):
    """Local maxima above thr, at least `radius` px apart, strongest first."""
    ys, xs = np.nonzero(score > thr)
    order = np.argsort(-score[ys, xs], kind="stable")
    taken, grid = [], {}
    cell = max(1, int(radius))
    for i in order:
        y, x = int(ys[i]), int(xs[i])
        gy, gx = y // cell, x // cell
        if any(math.hypot(y - py, x - px) < radius for dy in (-1, 0, 1) for dx in (-1, 0, 1)
               for py, px in grid.get((gy + dy, gx + dx), ())):
            continue
        grid.setdefault((gy, gx), []).append((y, x))
        taken.append((y, x))
    return taken


# ------------------------------------------------------------------ thin lines and their ends

_AROUND = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))      # clockwise from above


def _codes(a):
    """For each pixel, which of its eight neighbours are set, as a number from 0 to 255."""
    p = np.pad(a, 1).astype(np.uint8)
    out = np.zeros(a.shape, np.uint8)
    H, W = a.shape
    for bit, (dy, dx) in enumerate(_AROUND):
        out |= p[1 + dy:1 + dy + H, 1 + dx:1 + dx + W] << bit
    return out


def _thin_tables():
    """Which neighbourhoods let a pixel go, in the two halves of a round (Zhang and Suen, 1984)."""
    first, second = np.zeros(256, bool), np.zeros(256, bool)
    for c in range(256):
        n = [(c >> b) & 1 for b in range(8)]
        turns = sum(n[b] == 0 and n[(b + 1) % 8] == 1 for b in range(8))
        if 2 <= sum(n) <= 6 and turns == 1:
            up, right, down, left = n[0], n[2], n[4], n[6]
            first[c] = not (up and right and down) and not (right and down and left)
            second[c] = not (up and right and left) and not (up and down and left)
    return first, second


_THIN = _thin_tables()


def thin(a, rounds):
    """Wear every area down from its edge, at most `rounds` pixels deep, but keep a line one pixel wide."""
    a = a.copy()
    for _ in range(rounds):
        gone = 0
        for table in _THIN:
            off = a & table[_codes(a)]
            gone += int(off.sum())
            a &= ~off
        if not gone:
            break
    return a


def depth(a, most):
    """How many pixels each set pixel is from the edge of its area, at most `most`."""
    out = a.astype(np.int16)
    for _ in range(most - 1):
        a = shrink(a, 3)
        if not a.any():
            break
        out += a
    return out


def line_ends(lines, back):
    """The loose ends of thin lines: [(y, x, dy, dx, path)]. The direction points out of the end and is taken
    over the last `back` pixels. path: the pixels from the end inwards, until the line stops or forks."""
    n = np.array([bin(c).count("1") for c in range(256)], np.uint8)
    codes = _codes(lines)
    count = n[codes] * lines
    # an end has all its neighbours on one side: one, or two or three that touch each other
    sides = np.array([sum((c >> b) & 1 == 0 and (c >> (b + 1) % 8) & 1 == 1 for b in range(8)) for c in range(256)], np.uint8)
    groups = sides[codes]
    out = []
    H, W = lines.shape
    for y, x in zip(*np.nonzero(lines & (count <= 3) & (groups <= 1))):
        y, x = int(y), int(x)
        path, seen = [(y, x)], {(y, x)}
        while len(path) <= back:
            cy, cx = path[-1]
            near = [(cy + dy, cx + dx) for dy, dx in _AROUND if 0 <= cy + dy < H and 0 <= cx + dx < W
                    and lines[cy + dy, cx + dx] and (cy + dy, cx + dx) not in path]
            near = [q for q in near if q not in seen] or near            # round a corner the way on was seen before
            if not near or len(path) > 2 and groups[cy, cx] > 2:       # three ways lead off: a fork
                break
            near.sort(key=lambda q: abs(q[0] - cy) + abs(q[1] - cx))      # straight steps before slanted ones
            seen.update(near)
            path.append(near[0])
        ey, ex = path[-1]
        d = math.hypot(y - ey, x - ex)
        out.append((y, x, (y - ey) / d if d else 0.0, (x - ex) / d if d else 0.0, path))
    return out
