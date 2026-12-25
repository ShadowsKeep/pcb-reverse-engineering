"""Flatten a hand-held photo of the whole board into a straight, to-scale picture.

The board's long edges are parallel and its short edges are parallel, so the four
outermost edge lines give the camera tilt. The picture is warped so those four lines
become a rectangle of the board's size (width_mm x height_mm in board.json).

Usage (from your project folder):
  python rectify_photo.py photos/whole-top.jpg --side top
  python rectify_photo.py photos/whole-bottom.jpg --side bottom

Writes work/flat-top.jpg / work/flat-bottom.jpg (30 px/mm, 2 mm margin). The bottom side
is flipped left-right, so both pictures show the board as seen from the top.

--turn     turn the photo first, if the board lies on its side or upside down in it
--aspect   board width / height to use instead of board.json
--debug    also write the board mask next to the output and print the corners found

The solder mask may have any clear colour (green, blue, red, purple, yellow), on a background of another colour.
Needs Pillow and numpy only.
"""

import argparse
import os
import random
import sys

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import colour as K  # noqa: E402
import shapes as S  # noqa: E402

BOARD_W, BOARD_H = BD.BW, BD.BH


def board_mask(im, colour, work_w=700):
    """True where the picture shows board (solder mask or gold edge plating), and the scale used."""
    s = work_w / im.width
    small = im.resize((work_w, round(im.height * s)), Image.BILINEAR)
    m = K.board_pixels(small, colour)
    m = S.open_(S.close(m, 9), 5)              # close the gaps left by chips, labels and connectors, then drop specks
    return keep_largest(m), s


def keep_largest(m):
    lab, n = S.label(m)
    if not n:
        sys.exit("No board found in this photo. Is all of it in the picture, on a plain background of another colour?")
    return lab == int(np.argmax(np.bincount(lab[lab > 0])))


def supporting_line(pts, outward, tol=2.0, iters=4000, seed=1):
    """Line through the most points that has (almost) no points on its outer side.
    pts: Nx2 array. outward: unit-ish vector pointing away from the board.
    Returns (a, b, c) with a*x + b*y + c = 0, normal pointing outward."""
    rnd = random.Random(seed)
    best, best_score = None, -1
    n = len(pts)
    for _ in range(iters):
        p, q = pts[rnd.randrange(n)], pts[rnd.randrange(n)]
        d = q - p
        L = np.hypot(*d)
        if L < 30:
            continue
        nrm = np.array([-d[1], d[0]]) / L
        if nrm @ outward < 0:
            nrm = -nrm
        dist = (pts - p) @ nrm
        if (dist > tol).sum() > 0.01 * n:
            continue
        score = (np.abs(dist) <= tol).sum()
        if score > best_score:
            best_score, best = score, (nrm[0], nrm[1], -(nrm @ p))
    if best is None:
        sys.exit("could not fit an edge line")
    # refine with a least-squares fit on the inliers
    a, b, c = best
    dist = pts @ np.array([a, b]) + c
    inl = pts[np.abs(dist) <= tol]
    mean = inl.mean(axis=0)
    _, _, vt = np.linalg.svd(inl - mean)
    nrm = vt[1]
    if nrm @ outward < 0:
        nrm = -nrm
    return nrm[0], nrm[1], -(nrm @ mean)


def intersect(l1, l2):
    A = np.array([l1[:2], l2[:2]])
    return np.linalg.solve(A, -np.array([l1[2], l2[2]]))


def homography(src, dst):
    """3x3 H with dst ~ H @ src, from four point pairs."""
    A = []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    _, _, vt = np.linalg.svd(np.array(A, dtype=float))
    return vt[-1].reshape(3, 3)


def find_corners(im, colour, debug_path=None):
    m, s = board_mask(im, colour)
    H, W = m.shape
    rows = np.nonzero(m.any(axis=1))[0]
    cols = np.nonzero(m.any(axis=0))[0]
    left = np.array([(np.argmax(m[y]), y) for y in rows], dtype=float)
    right = np.array([(W - 1 - np.argmax(m[y][::-1]), y) for y in rows], dtype=float)
    top = np.array([(x, np.argmax(m[:, x])) for x in cols], dtype=float)
    bottom = np.array([(x, H - 1 - np.argmax(m[:, x][::-1])) for x in cols], dtype=float)
    lL = supporting_line(left, np.array([-1.0, 0.0]))
    lR = supporting_line(right, np.array([1.0, 0.0]))
    lT = supporting_line(top, np.array([0.0, -1.0]))
    lB = supporting_line(bottom, np.array([0.0, 1.0]))
    corners = [intersect(lT, lL), intersect(lT, lR), intersect(lB, lR), intersect(lB, lL)]
    if debug_path:
        Image.fromarray((m * 255).astype("uint8")).save(debug_path)
    return [c / s for c in corners]  # TL, TR, BR, BL in full-size pixels


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo", help="a photo that shows the whole board, straight from above")
    ap.add_argument("--side", choices=("top", "bottom"), required=True, help="the side of the board the photo shows")
    ap.add_argument("--ppmm", type=float, default=BD.FLAT_PPMM, help="pixels per mm of the result (default %(default)s)")
    ap.add_argument("--aspect", type=float, default=BOARD_W / BOARD_H, help="width divided by height, if not as in board.json")
    ap.add_argument("--margin", type=float, default=BD.MARGIN, help="mm of background kept around the board")
    ap.add_argument("--turn", type=int, choices=(0, 90, 180, 270), default=0, help="turn the photo clockwise first")
    ap.add_argument("--debug", action="store_true", help="also save what was taken for board")
    a = ap.parse_args()
    a.out = BD.flat(a.side)
    a.mirror = a.side == "bottom"      # the bottom is flipped left-right so it lines up with the top view

    im = ImageOps.exif_transpose(Image.open(a.photo)).convert("RGB")
    if a.turn:
        im = im.rotate(-a.turn, expand=True)
    colour = K.in_photo(im)
    print("solder mask: %s" % K.name(colour))
    tl, tr, br, bl = find_corners(im, colour, a.out + ".mask.png" if a.debug else None)
    ratio = ((np.hypot(*(tr - tl)) + np.hypot(*(br - bl))) / (np.hypot(*(bl - tl)) + np.hypot(*(br - tr))))
    if a.debug:
        print("corners TL TR BR BL:", [tuple(round(float(v)) for v in c) for c in (tl, tr, br, bl)])
        print("photo ratio w/h: %.4f" % ratio)
    off = abs(np.log(ratio / a.aspect))
    if off > 0.12:
        if abs(np.log(ratio * a.aspect)) < 0.12:
            sys.exit("In this photo the board lies on its side: it is %.2f times as wide as it is high, and board.json says %.2f.\n"
                     "Turn it with  --turn 90  or  --turn 270  (clockwise), so that it stands as you measured it."
                     % (ratio, a.aspect))
        print("Careful: in the photo the board is %.2f times as wide as it is high, and board.json says %.2f. Check the size\n"
              "in board.json, and that all four edges are in the picture." % (ratio, a.aspect))

    bw, bh = BOARD_H * a.aspect, BOARD_H
    mg = a.margin
    W, Hh = round((bw + 2 * mg) * a.ppmm), round((bh + 2 * mg) * a.ppmm)
    x0, y0, x1, y1 = mg * a.ppmm, mg * a.ppmm, (mg + bw) * a.ppmm, (mg + bh) * a.ppmm
    dst = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if a.mirror:
        dst = [(x1, y0), (x0, y0), (x0, y1), (x1, y1)]
    # PIL wants the map from output pixels back to input pixels
    Hm = homography(dst, [tuple(c) for c in (tl, tr, br, bl)])
    Hm = Hm / Hm[2, 2]
    out = im.transform((W, Hh), Image.PERSPECTIVE, tuple(Hm.flatten()[:8]), Image.BICUBIC)
    out.save(a.out, quality=90)
    with open(a.out + ".source.txt", "w", encoding="utf-8") as fh:
        fh.write(BD.photo_name(a.photo))
    print("wrote %s  %dx%d px  (%.1f px/mm, board %.1f x %.1f mm, origin at %.1f mm margin)"
          % (a.out, W, Hh, a.ppmm, bw, bh, mg))


if __name__ == "__main__":
    main()
