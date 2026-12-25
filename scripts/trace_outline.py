"""Trace the board outline and find its holes from the two flattened overview photos.

Usage (from your project folder):
  python trace_outline.py

Reads   work/flat-top.jpg, work/flat-bottom.jpg   (made by rectify_photo.py)
Writes  data/outline-traced.csv   the traced outline: x, y in mm from the board's top-left corner
        data/outline.csv          started as a copy; this is the one the other scripts use, so
                                  tidy it by hand if the trace is ragged (it is never overwritten)
        data/holes.csv            started from the round holes found (never overwritten)

Needs Pillow and numpy only.
"""

import argparse
import csv
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import colour as K  # noqa: E402
import shapes as S  # noqa: E402

PPMM, MARGIN = BD.FLAT_PPMM, BD.MARGIN
WORK = 20.0  # px/mm used for tracing


def mask_of(path):
    im = Image.open(path).convert("RGB")
    im = im.resize((round(im.width * WORK / PPMM), round(im.height * WORK / PPMM)), Image.BILINEAR)
    return K.board_pixels(im, K.of_board())


def trace(m):
    """Moore-neighbour boundary trace of the single blob in m. Returns [(x, y)]."""
    ys, xs = np.nonzero(m)
    y0 = ys.min()
    x0 = xs[ys == y0].min()
    nb = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]  # (dy, dx) clockwise from north
    H, W = m.shape
    pts = [(x0, y0)]
    cur, back = (y0, x0), 6  # we arrived "from the west"
    while True:
        for i in range(8):
            d = (back + 1 + i) % 8
            yy, xx = cur[0] + nb[d][0], cur[1] + nb[d][1]
            if 0 <= yy < H and 0 <= xx < W and m[yy, xx]:
                back = (d + 4) % 8
                cur = (yy, xx)
                break
        else:
            break
        if cur == (y0, x0):
            break
        pts.append((cur[1], cur[0]))
        if len(pts) > 200000:
            break
    return pts


def simplify(pts, tol):
    """Douglas-Peucker on a closed polygon."""
    pts = np.array(pts, dtype=float)
    far = int(np.argmax(((pts - pts[0]) ** 2).sum(axis=1)))

    def dp(seg):
        if len(seg) < 3:
            return seg[:1]
        a, b = seg[0], seg[-1]
        d = b - a
        L = np.hypot(*d) or 1.0
        dist = np.abs((seg[:, 0] - a[0]) * d[1] - (seg[:, 1] - a[1]) * d[0]) / L
        i = int(np.argmax(dist))
        if dist[i] <= tol:
            return seg[:1]
        return np.vstack([dp(seg[: i + 1]), dp(seg[i:])])

    sys.setrecursionlimit(10000)
    return np.vstack([dp(pts[: far + 1]), dp(np.vstack([pts[far:], pts[:1]]))])


def snap(poly, min_len=1.2, max_deg=3.0):
    """Make long, nearly horizontal/vertical edges exactly horizontal/vertical."""
    p = poly.copy()
    n = len(p)
    for _ in range(2):
        for i in range(n):
            j = (i + 1) % n
            d = p[j] - p[i]
            L = np.hypot(*d)
            if L < min_len:
                continue
            ang = np.degrees(np.arctan2(abs(d[1]), abs(d[0])))
            if ang < max_deg:
                p[i, 1] = p[j, 1] = (p[i, 1] + p[j, 1]) / 2
            elif ang > 90 - max_deg:
                p[i, 0] = p[j, 0] = (p[i, 0] + p[j, 0]) / 2
    return p


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    top = mask_of(BD.flat("top"))
    bot = mask_of(BD.flat("bottom"))
    both = S.close(top | bot, 5)

    # the background is what is not board and reaches the border of the picture
    H, W = both.shape
    lab, _ = S.label(~both)
    outside = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    solid = ~(np.isin(lab, outside[outside > 0]))         # the board with every enclosed gap filled
    lab, n = S.label(solid)
    if not n:
        sys.exit("No board found in the flattened photos.")
    solid = lab == int(np.argmax(np.bincount(lab[lab > 0])))
    # smooth the edge: removes the small plated edge slots and photo noise
    solid = S.open_(S.close(solid, 13), 7)

    poly = simplify(trace(solid), tol=0.18 * WORK)
    poly = (poly + 0.5) / WORK - MARGIN
    poly = snap(poly)
    with open(os.path.join(BD.DATA, "outline-traced.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["x_mm", "y_mm"])
        for x, y in poly:
            w.writerow(["%.2f" % x, "%.2f" % y])
    print("outline: %d points, bounding box %.2f x %.2f mm"
          % (len(poly), np.ptp(poly[:, 0]), np.ptp(poly[:, 1])))

    # holes: gaps in both photos that show what is behind the board: dark, or the colour of the table
    def see_through(path):
        a = np.asarray(Image.open(path).convert("RGB").resize((W, H), Image.BILINEAR), np.float32)
        table = np.median(a[~S.grow(solid, 9)], axis=0)
        like_table = np.abs(a / (a.sum(axis=2, keepdims=True) + 1) - table / table.sum()).max(axis=2) < 0.035
        lum = a.mean(axis=2)
        return (lum < 75) | like_table & (lum < 1.15 * table.mean())
    gaps = solid & ~top & ~bot & see_through(BD.flat("top")) & see_through(BD.flat("bottom"))
    lab, n = S.label(S.open_(S.close(gaps, 3), 5))
    st = S.stats(lab, n)
    cands = []
    print("hole candidates (x_mm, y_mm, diameter_mm, roundness):")
    for i in range(1, n + 1):
        area = st["area"][i]
        if area < 0.2 * WORK * WORK:
            continue
        dia = 2 * np.sqrt(area / np.pi) / WORK
        box = max(st["x1"][i] - st["x0"][i] + 1, st["y1"][i] - st["y0"][i] + 1) / WORK
        hx, hy = st["cx"][i] / WORK - MARGIN + 0.025, st["cy"][i] / WORK - MARGIN + 0.025
        print("  %.2f, %.2f, %.2f, %.2f" % (hx, hy, dia, dia / box))
        cands.append((hx, hy, dia, dia / box))
    # first run: start the two hand-editable files from what was traced
    final = os.path.join(BD.DATA, "outline.csv")
    if not os.path.exists(final):
        with open(os.path.join(BD.DATA, "outline-traced.csv")) as src, open(final, "w", newline="") as dst:
            dst.write(src.read())
        print("data/outline.csv started from the traced outline: tidy it by hand if needed")
    holes = os.path.join(BD.DATA, "holes.csv")
    if not os.path.exists(holes):
        with open(holes, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["x_mm", "y_mm", "dia_mm", "note"])
            for hx, hy, dia, rnd in cands:
                if dia >= 1.0 and rnd >= 0.8:           # smaller round gaps are vias, not holes
                    w.writerow(["%.2f" % hx, "%.2f" % hy, "%.1f" % dia, "traced"])
        print("data/holes.csv started from the round holes of 1 mm and up")


if __name__ == "__main__":
    main()
