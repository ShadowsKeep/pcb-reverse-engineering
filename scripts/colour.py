"""What colour is this board's solder mask, and which pixels are mask?

Nothing else in the tools may assume a green board. mask_colour() measures the mask on the flattened
overview photos, and is_mask() says for each pixel whether it has that colour, bright or dark.

The mask needs a colour of its own. On a black, white or grey board the mask looks like the parts, the
print and the solder, so the tools say so and stop.

Needs Pillow and numpy.
"""

import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import shapes as S  # noqa: E402

GREY = 1.0 / 3.0
NAMES = (("red", 0), ("yellow", 55), ("green", 130), ("blue", 220), ("purple", 285), ("red", 360))


class NoColour(Exception):
    """The mask has no clear colour of its own."""


def _share(rgb):
    """Colour without brightness: the share of red and of green in each pixel, measured from grey."""
    rgb = np.asarray(rgb, np.float32) + 2.0
    total = rgb.sum(axis=-1)
    return rgb[..., 0] / total - GREY, rgb[..., 1] / total - GREY


def measure(rgb):
    """The mask's colour in a picture of the board: (red share, green share) away from grey."""
    r, g = _share(rgb)
    r, g = r.ravel(), g.ravel()
    strong = np.hypot(r, g) > 0.055                      # grey, black and white say nothing
    if strong.mean() < 0.25:
        raise NoColour("Less than a quarter of the board has a clear colour, so the solder mask looks black, white or "
                       "grey. These tools need a coloured mask: green, blue, red, purple or yellow.")
    r, g = r[strong], g[strong]
    # the most common direction, then the middle of what lies that way
    turn = np.degrees(np.arctan2(g, r)) % 360
    hist = np.bincount((turn / 5).astype(int) % 72, minlength=72).astype(float)
    hist = hist + np.roll(hist, 1) + np.roll(hist, -1)
    top = (int(np.argmax(hist)) + 0.5) * 5
    near = np.abs((turn - top + 180) % 360 - 180) < 25
    return float(np.median(r[near])), float(np.median(g[near]))


def is_mask(rgb, colour):
    """True for pixels with the mask's colour, over copper or over bare board, in light or in shade."""
    r, g = _share(rgb)
    mr, mg = colour
    size = mr * mr + mg * mg
    along = (r * mr + g * mg) / size                     # 0 is grey, 1 is the mask itself
    across = np.abs(r * mg - g * mr) / size              # how far off to another colour
    light = np.asarray(rgb, np.float32).max(axis=-1)
    return (along > 0.42) & (across < 0.45 + 0.25 * np.clip(along - 1, 0, 4)) & (light > 12)


def name(colour):
    """A plain word for the colour, for messages."""
    r, g = colour
    red, green = r + GREY, g + GREY
    blue = 1 - red - green
    top, low = max(red, green, blue), min(red, green, blue)
    if top == red:
        hue = 60 * ((green - blue) / (top - low))
    elif top == green:
        hue = 60 * ((blue - red) / (top - low)) + 120
    else:
        hue = 60 * ((red - green) / (top - low)) + 240
    return min(NAMES, key=lambda n: abs(hue % 360 - n[1]))[0]


def in_photo(im):
    """The mask colour in a photo of the whole board: measured in the middle, where the board is."""
    if BD.CFG.get("mask_rgb"):
        return of_board()
    im = im.crop((im.width // 4, im.height // 4, im.width * 3 // 4, im.height * 3 // 4)).convert("RGB")
    im.thumbnail((500, 500))
    try:
        return measure(np.asarray(im).reshape(-1, 3))
    except NoColour as e:
        stop(e)


def stop(e):
    sys.exit("%s\nIf that is wrong, give the mask's colour in board.json, for example  \"mask_rgb\": [20, 80, 50]" % e)


def board_pixels(im, colour):
    """True where a picture shows board: solder mask, or the gold plating some boards have along their edge."""
    a = np.asarray(im.convert("RGB"))
    m = is_mask(a, colour)
    f = a.astype(np.float32)
    top, low = f.max(axis=-1), f.min(axis=-1)
    gold = (f[..., 0] >= f[..., 1]) & (f[..., 1] > f[..., 2] + 0.2 * top) & (top - low > 0.35 * top) & (top > 80)
    return m | gold & S.grow(m, 2 * max(1, im.width // 160) + 1)


_known = {}


def of_board():
    """The mask colour of this project: from board.json ("mask_rgb"), or measured and kept in work/mask.json."""
    if "colour" in _known:
        return _known["colour"]
    given = BD.CFG.get("mask_rgb")
    if given:
        r, g = _share(np.array(given, np.float32))
        _known["colour"] = (float(r), float(g))
        return _known["colour"]
    found = []
    for side in ("top", "bottom"):
        path = BD.flat(side)
        if not os.path.exists(path):
            continue
        im = Image.open(path).convert("RGB")
        edge = int((BD.MARGIN + 1.0) * BD.FLAT_PPMM)
        im = im.crop((edge, edge, im.width - edge, im.height - edge))
        im.thumbnail((500, 500))
        found.append(np.asarray(im).reshape(-1, 3))
    if not found:
        raise FileNotFoundError(2, "No such file", BD.flat("top"))
    try:
        _known["colour"] = measure(np.concatenate(found))
    except NoColour as e:
        stop(e)
    with open(os.path.join(BD.WORK, "mask.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(colour=_known["colour"], name=name(_known["colour"])), fh)
    return _known["colour"]
