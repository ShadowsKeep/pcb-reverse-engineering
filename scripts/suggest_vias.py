"""Check the vias of one side against the other side.

A via goes through the board, so every via on one side has a partner on the other unless
a part covers it. For each via with no partner within 0.7 mm, this looks at the other
side's map near that spot (the two sides line up to about half a millimetre) for the
picture of a via: a small dark hole with a bright ring. Clear ones are suggested.

Usage (from your project folder):
  python suggest_vias.py --side bottom [--out suggestions.csv]
  python suggest_vias.py --side top

Prints how many were found, and the vias on --side that have no partner and are not under
a known part on the other side (worth a look: they may be false). Nothing is changed.
Draw the suggestions on review pictures with:
  python find_features.py --tiles --side bottom --extra suggestions.csv

A suggestion is a hint, not a fact: chip leads and connector pins can look like vias.
"""

import argparse
import csv
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import find_features as F  # noqa: E402
import shapes as S  # noqa: E402

FAR = 0.7             # mm two sides may be off and still show the same via
LOOK = 0.9            # mm round the expected place that is searched
CLEAR = 0.33          # how much darker the hole must be than its ring


def like_a_via(v):
    """For every pixel: how much it looks like the middle of a via. Milder than the detector, which also wants an
    unbroken ring: here a via is expected, so a half hidden one is worth showing."""
    lum, other = S.Smooth(v.lum, int(2 * F.WORK)), S.Smooth(~v.mask, int(2 * F.WORK))
    ring = S.disc(0.31 * F.WORK, 0.16 * F.WORK)
    round_, hole = lum(ring), lum(S.disc(0.085 * F.WORK))
    return np.clip((round_ - hole) / (round_ + 1.0), 0, 1) * other(ring)


def nearest(score, v, x, y, taken):
    """The best place near (x, y) that is not on a via already known: (score, x, y)."""
    r = int(LOOK * F.WORK)
    cy, cx = int(v.px(y)), int(v.px(x))
    y0, x0 = max(0, cy - r), max(0, cx - r)
    win = score[y0:cy + r + 1, x0:cx + r + 1]
    if not win.size:
        return 0.0, x, y
    yy, xx = np.mgrid[y0:y0 + win.shape[0], x0:x0 + win.shape[1]]
    away = np.hypot(yy - cy, xx - cx) / F.WORK
    win = np.where(away <= LOOK, win - 0.12 * away, 0)
    for a, b in taken:
        win[np.hypot(v.mm(xx) - a, v.mm(yy) - b) < 0.45] = 0
    k = np.unravel_index(int(np.argmax(win)), win.shape)
    return float(win[k]), v.mm(x0 + int(k[1])), v.mm(y0 + int(k[0]))


def under(boxes, x, y):
    return any(float(b["x0_mm"]) - 0.3 <= x <= float(b["x1_mm"]) + 0.3 and float(b["y0_mm"]) - 0.3 <= y <= float(b["y1_mm"]) + 0.3
               for b in boxes)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--side", choices=("top", "bottom"), default="bottom", help="the side to search (default %(default)s)")
    ap.add_argument("--out", default="", help="write the suggestions to this file")
    a = ap.parse_args()
    hint = "top" if a.side == "bottom" else "bottom"
    final = F.apply_review(F.load_auto())
    here = [(f["x"], f["y"], f["id"]) for f in final if f["kind"] == "via" and f["side"] == a.side]
    there = [(f["x"], f["y"], f["id"]) for f in final if f["kind"] == "via" and f["side"] == hint]
    v = F.View(a.side)
    score = like_a_via(v) * v.inside
    taken = [(x, y) for x, y, _ in here]
    out, weak = [], 0
    for x, y, vid in there:
        if any(math.hypot(x - hx, y - hy) < FAR for hx, hy, _ in here):
            continue
        s, bx, by = nearest(score, v, x, y, taken)
        if s >= CLEAR:
            out.append((bx, by, s, vid))
            taken.append((bx, by))
        else:
            weak += 1
    print("%s vias with no partner on the %s side: %d" % (hint, a.side, len(out) + weak))
    print("  clear via picture found nearby: %d (suggested)" % len(out))
    print("  nothing clear nearby:           %d (hidden under a part, or one of the two is wrong)" % weak)
    boxes = [r for r in BD.rows("known-parts.csv") if r["side"] == hint]
    boxes += [r for r in BD.rows("placeholders.csv") if (r.get("side") or "top") == hint]
    lone = [vid for x, y, vid in here
            if not any(math.hypot(x - tx, y - ty) < FAR for tx, ty, _ in there) and not under(boxes, x, y)]
    print("%s vias with no partner and not under a %s-side part: %d" % (a.side, hint, len(lone)))
    print("  " + " ".join(lone))
    if a.out:
        with open(a.out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["id", "side", "kind", "x_mm", "y_mm", "w_mm", "h_mm", "score", "hint"])
            for i, (x, y, s, vid) in enumerate(out, 1):
                w.writerow(["n%d" % i, a.side, "via", "%.2f" % x, "%.2f" % y, "0.60", "0.60", "%.2f" % s, vid])


if __name__ == "__main__":
    main()
