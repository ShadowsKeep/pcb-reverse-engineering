"""Draw a made-up circuit board and "photograph" it, so every step can be tried without a board.

Usage:
  python demo_board.py my-demo                 makes the folder my-demo with photos and a board.json
  python demo_board.py my-demo --mask blue     another colour of solder mask

Then go into that folder and run the steps in the README, in order.

Writes
  board.json                 the project file
  photos/whole-top.jpg       a photo of each whole side
  photos/whole-bottom.jpg
  photos/top-01.jpg ...      close-ups from different spots, each at an angle
  data/known-parts.csv       where the three named parts and their pins are, as export_kicad.py
  data/known-pads.csv        would write them
  data/placement.csv         the same three parts for export_kicad.py
  truth.json                 the right answer: every pin, via, pad and part, and what is joined

The board is a drawing. Its photos are tilted, unevenly lit, a little blurred and noisy, but a real
photo is harder: good results here do not promise good results on a real board.

Every name and size on it is made up. Needs Pillow and numpy.
"""

import argparse
import csv
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

BW, BH = 40.0, 30.0
EDGE = 5.0                    # mm of table drawn round the board
PP = 60.0                     # pixels per mm of the drawing
TRACK, VIA_D, DRILL, GAP = 0.25, 0.6, 0.3, 0.2
HOLES = [(3.0, 3.0), (37.0, 3.0), (3.0, 27.0), (37.0, 27.0)]
HOLE_D = 2.6

# colour of the mask over bare board, and over copper
MASKS = {
    "green": ((17, 78, 47), (33, 116, 71)),
    "blue": ((13, 38, 88), (26, 66, 136)),
    "red": ((104, 16, 22), (156, 33, 38)),
    "purple": ((52, 20, 78), (88, 42, 124)),
    "black": ((22, 23, 25), (39, 41, 43)),
}

CHIP, TAN, SILVER, GOLD = (40, 40, 42), (166, 126, 86), (196, 196, 190), (214, 170, 82)


def _two(ref, x, y, turn, dx, w, h, body, look):
    """A part with two ends, lying (turn 0) or standing (turn 90)."""
    a, b = ((-dx, 0), (dx, 0)) if turn == 0 else ((0, -dx), (0, dx))
    pw, ph = (w, h) if turn == 0 else (h, w)
    bw, bh = body if turn == 0 else (body[1], body[0])
    pins = [("1", x + a[0], y + a[1], pw, ph), ("2", x + b[0], y + b[1], pw, ph)]
    return dict(ref=ref, x=x, y=y, w=bw, h=bh, look=look, pins=pins, turn=turn)


def _rows(ref, x, y, n, pitch, dx, w, h, body, text):
    """A chip with n pins in two rows, pin 1 at the top left."""
    half = n // 2
    pins = []
    for k in range(half):
        dy = (k - (half - 1) / 2) * pitch
        pins.append((str(k + 1), x - dx, y + dy, w, h))
        pins.append((str(n - k), x + dx, y + dy, w, h))
    pins.sort(key=lambda p: int(p[0]))
    return dict(ref=ref, x=x, y=y, w=body[0], h=body[1], look="chip", pins=pins, text=text, turn=0)


def parts():
    """Every part: side, reference, middle, body and pins (number, x, y, width, height)."""
    res = lambda ref, x, y, turn: _two(ref, x, y, turn, 0.825, 0.8, 0.95, (1.6, 0.8), "resistor")   # noqa: E731
    cap = lambda ref, x, y, turn: _two(ref, x, y, turn, 0.775, 0.9, 0.95, (1.6, 0.8), "capacitor")  # noqa: E731
    top = [
        dict(ref="J1", x=2.6, y=15.0, w=2.5, h=15.2, look="header", turn=0,
             pins=[(str(k + 1), 2.6, 8.65 + 2.54 * k, 1.7, 1.7) for k in range(6)]),
        _rows("U1", 13.0, 9.0, 8, 1.27, 2.475, 1.95, 0.6, (3.9, 4.9), ("DEMO", "8A")),
        _rows("U2", 26.0, 14.0, 14, 0.65, 2.8625, 1.475, 0.4, (4.4, 5.0), ("DEMO", "14B")),
        res("R1", 9.0, 4.0, 0), res("R2", 17.0, 4.0, 0), res("R3", 9.0, 20.0, 90), res("R4", 13.5, 20.0, 90),
        res("R5", 33.0, 9.0, 0), res("R6", 33.0, 20.0, 0),
        cap("C1", 18.8, 9.0, 90), cap("C2", 20.4, 14.5, 90), cap("C3", 32.4, 14.0, 90), cap("C4", 7.4, 9.0, 90),
        _two("D1", 24.5, 22.0, 0, 1.65, 0.9, 1.2, (2.7, 1.6), "diode"),
    ]
    bottom = [
        dict(ref="Q1", x=20.0, y=20.0, w=1.3, h=2.9, look="chip3", turn=0,
             pins=[("1", 18.95, 19.05, 1.3, 0.6), ("2", 18.95, 20.95, 1.3, 0.6), ("3", 21.05, 20.0, 1.3, 0.6)]),
        res("R7", 29.0, 6.5, 0), cap("C5", 12.0, 15.0, 90),
    ]
    for p in top:
        p["side"] = "top"
    for p in bottom:
        p["side"] = "bottom"
    return top + bottom


# reference, side, x, y, diameter, metal
TESTPADS = [
    ("TP1", "top", 18.0, 25.0, 1.2, SILVER), ("TP2", "top", 21.5, 26.5, 1.0, SILVER), ("TP3", "top", 36.6, 14.0, 1.2, GOLD),
    ("TP4", "top", 30.5, 25.5, 1.5, SILVER), ("TP5", "top", 22.5, 5.0, 1.0, GOLD), ("TP6", "top", 28.0, 4.0, 1.2, SILVER),
    ("TP7", "bottom", 8.0, 25.0, 1.2, SILVER), ("TP8", "bottom", 33.5, 17.0, 1.0, SILVER),
]

NETS = {
    "VCC": "J1.1 U1.8 U2.14 C1.1 C2.1 R1.1 TP1 C5.1",
    "GND": "J1.2 U1.4 U2.7 C1.2 C2.2 C3.2 C4.2 C5.2 Q1.2 TP2 D1.1",
    "SDA": "J1.3 U1.5 U2.1 TP5", "SCL": "J1.4 U1.6 U2.2 R1.2", "TX": "J1.5 U2.12 TP7", "RX": "J1.6 U2.13 R3.1",
    "OSC1": "U1.1 R2.1 C4.1", "OSC2": "U1.2 R2.2 TP8", "SENSE": "U1.3 R4.1", "ALERT": "U1.7 R3.2",
    "SENSE2": "U2.3 R4.2", "GATE": "U2.4 Q1.1", "BIAS": "U2.5 R7.1", "LED": "U2.6 D1.2", "OUT1": "U2.8 R6.1",
    "OUT2": "U2.9 R5.1", "REF": "U2.10 C3.1 TP3", "BIAS2": "U2.11 R7.2", "DRAIN": "Q1.3 R6.2 TP4", "OUT3": "R5.2 TP6",
}


def pads():
    """Every pin and test pad: name, net, side ("both" for pins through the board), place and size."""
    net_of = {name: net for net, names in NETS.items() for name in names.split()}
    out = []
    for p in parts():
        for num, x, y, w, h in p["pins"]:
            name = "%s.%s" % (p["ref"], num)
            out.append(dict(name=name, net=net_of.get(name, name), side="both" if p["look"] == "header" else p["side"],
                            x=x, y=y, w=w, h=h, round=p["look"] == "header"))
    for ref, side, x, y, d, _ in TESTPADS:
        out.append(dict(name=ref, net=net_of[ref], side=side, x=x, y=y, w=d, h=d, round=True))
    return out


LAYOUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_board.json")       # where the traces run


def tracks():
    """The copper lines and vias: {net: {"top": [[(x, y), ...], ...], "bottom": [...], "vias": [(x, y), ...]}}."""
    with open(LAYOUT, encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ drawing

def _px(v):
    return (v + EDGE) * PP


def _size():
    return int(round((BW + 2 * EDGE) * PP)), int(round((BH + 2 * EDGE) * PP))


def _box(d, x, y, w, h, fill, grow=0.0, corner=0.0):
    a = (_px(x - w / 2 - grow), _px(y - h / 2 - grow), _px(x + w / 2 + grow), _px(y + h / 2 + grow))
    if corner:
        d.rounded_rectangle(a, radius=corner * PP, fill=fill)
    else:
        d.rectangle(a, fill=fill)


def _dot(d, x, y, dia, fill):
    r = dia / 2
    d.ellipse((_px(x - r), _px(y - r), _px(x + r), _px(y + r)), fill=fill)


def _line(d, pts, width, fill):
    d.line([(_px(x), _px(y)) for x, y in pts], fill=fill, width=int(round(width * PP)))
    for x, y in pts:
        _dot(d, x, y, width, fill)


def _pad(d, p, fill, grow=0.0):
    if p["round"]:
        _dot(d, p["x"], p["y"], p["w"] + 2 * grow, fill)
    else:
        _box(d, p["x"], p["y"], p["w"], p["h"], fill, grow)


def _font(mm):
    """The font that comes with Pillow, so the board is the same on every computer."""
    return ImageFont.load_default(int(mm * PP))


def _text(im, x, y, words, mm, fill, mirrored, turn=0):
    """Printed text, middle at x, y. On the bottom side it is drawn mirrored, as seen through the board."""
    f = _font(mm)
    left, upper, right, lower = f.getbbox(words)
    t = Image.new("L", (right - left + 4, lower - upper + 4), 0)
    ImageDraw.Draw(t).text((2 - left, 2 - upper), words, fill=255, font=f)
    if turn:
        t = t.rotate(turn, expand=True)
    if mirrored:
        t = t.transpose(Image.FLIP_LEFT_RIGHT)
    im.paste(fill, (int(_px(x) - t.width / 2), int(_px(y) - t.height / 2)), t)


def copper(side):
    """A picture of the copper of one side: white where there is some."""
    im = Image.new("L", _size(), 0)
    d = ImageDraw.Draw(im)
    t, ps = tracks(), pads()
    if side == "bottom":            # the ground area fills what the other nets leave free
        _box(d, BW / 2, BH / 2, BW - 1.0, BH - 1.0, 255)
        for x, y in HOLES:
            _dot(d, x, y, HOLE_D + 1.0, 0)
        for net, k in t.items():
            if net == "GND":
                continue
            for line in k[side]:
                _line(d, line, TRACK + 2 * 0.3, 0)
            for x, y in k["vias"]:
                _dot(d, x, y, VIA_D + 2 * 0.3, 0)
        for p in ps:
            if p["net"] != "GND" and p["side"] in (side, "both"):
                _pad(d, p, 0, 0.3)
    for k in t.values():
        for line in k[side]:
            _line(d, line, TRACK, 255)
        for x, y in k["vias"]:
            _dot(d, x, y, VIA_D + 0.1, 255)
    for p in ps:
        if p["side"] in (side, "both"):
            _pad(d, p, 255, 0.05)
    return im


def draw_side(side, mask="green", seed=1):
    """One side of the board, seen from the top (so the bottom is mirrored), with some table round it."""
    rnd = np.random.default_rng(seed + (side == "bottom"))
    bare, over = MASKS[mask]
    W, H = _size()
    im = Image.new("RGB", (W, H), (172, 166, 158))
    d = ImageDraw.Draw(im)
    _box(d, BW / 2, BH / 2, BW, BH, bare, corner=1.0)
    im.paste(over, (0, 0), copper(side).filter(ImageFilter.GaussianBlur(0.04 * PP)))
    d = ImageDraw.Draw(im)
    rim = tuple(int(c * 0.55) for c in bare)
    ps = [p for p in pads() if p["side"] in (side, "both")]
    metal = {ref: m for ref, _, _, _, _, m in TESTPADS}
    ink, back = (226, 228, 220), side == "bottom"

    for p in ps:
        _pad(d, p, rim, 0.07)
        _pad(d, p, metal.get(p["name"], SILVER))
    for k in tracks().values():
        for x, y in k["vias"]:
            _dot(d, x, y, VIA_D + 0.1, rim)
            _dot(d, x, y, VIA_D, (188, 176, 142))
            _dot(d, x, y, DRILL, (24, 20, 18))
    for x, y in HOLES:
        _dot(d, x, y, HOLE_D, (60, 57, 54))

    for p in parts():
        x, y, w, h, look = p["x"], p["y"], p["w"], p["h"], p["look"]
        if look == "header":
            for num, px, py, pw, _ in p["pins"]:
                _dot(d, px, py, pw * 0.62, (226, 226, 222) if back else (150, 148, 140))
                if not back:
                    _box(d, px, py, 0.64, 0.64, (222, 196, 120))
            if side == "top":
                _box(d, x, y, w + 0.3, h + 0.3, ink)
                _box(d, x, y, w + 0.1, h + 0.1, bare)
                _box(d, x, y, w, h, (30, 30, 32))
                for num, px, py, pw, _ in p["pins"]:
                    _box(d, px, py, 0.64, 0.64, (222, 196, 120))
            continue
        if p["side"] != side:
            continue
        if look in ("chip", "chip3"):
            for num, px, py, pw, ph in p["pins"]:
                _box(d, px, py, pw * 0.86, ph * 0.62, (206, 206, 202))
            _box(d, x, y, w, h, CHIP, corner=0.1)
            if look == "chip":
                _dot(d, x - w / 2 + 0.6, y - h / 2 + 0.6, 0.5, (26, 26, 28))
                for k, words in enumerate(p["text"]):
                    _text(im, x, y - 0.5 + 1.2 * k, words, 0.95, (176, 176, 172), back)
                d = ImageDraw.Draw(im)
            else:
                _text(im, x, y, "D3", 0.8, (180, 180, 176), back, 90)
                d = ImageDraw.Draw(im)
        elif look == "diode":
            for num, px, py, pw, ph in p["pins"]:
                _box(d, px, py, pw * 0.9, ph * 0.5, (206, 206, 202))
            _box(d, x, y, w, h, CHIP, corner=0.08)
            _box(d, x - w / 2 + 0.35, y, 0.25, h, (186, 186, 182))
        else:
            _box(d, x, y, w, h, (206, 204, 198))
            lying = p["turn"] == 0
            bw, bh = (w * 0.62, h) if lying else (w, h * 0.62)
            _box(d, x, y, bw, bh, TAN if look == "capacitor" else (34, 34, 36))
            if look == "resistor":
                _text(im, x, y, "103", 0.42, (214, 214, 210), back, 0 if lying else 90)
                d = ImageDraw.Draw(im)
        far = h / 2 + 0.75 if p["ref"][0] in "UQD" else 1.0
        if p["turn"] == 90:
            _text(im, x + 1.05, y, p["ref"], 0.8, ink, back, 90)
        else:
            _text(im, x, y - far, p["ref"], 0.8, ink, back)
        d = ImageDraw.Draw(im)
    for ref, s, x, y, dia, _ in TESTPADS:
        if s == side:
            _text(im, x, y + dia / 2 + 0.6, ref, 0.7, ink, back)
    _text(im, 20.0, 1.3 if side == "bottom" else 28.8, "DEMO BOARD REV A", 0.9, ink, back)

    # the surface is never one flat colour
    a = np.asarray(im, np.float32)
    small = rnd.normal(0, 1, (H // 40 + 2, W // 40 + 2)).astype(np.float32)
    cloud = np.asarray(Image.fromarray(small).resize((W, H), Image.BICUBIC))
    a = a * (1 + 0.035 * cloud)[..., None] + rnd.normal(0, 2.5, (H, W, 1)).astype(np.float32)
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


# ------------------------------------------------------------------ taking the photos

def camera(cx, cy, ppmm, deg, tilt, size):
    """3x3 matrix from millimetres on the board to pixels in the photo."""
    a = math.radians(deg)
    turn = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    lean = np.array([[1, 0, 0], [0, 1, 0], [tilt[0], tilt[1], 1]])
    return (np.array([[1, 0, size[0] / 2], [0, 1, size[1] / 2], [0, 0, 1]]) @ np.diag([ppmm, ppmm, 1.0]) @ lean @ turn
            @ np.array([[1, 0, -cx], [0, 1, -cy], [0, 0, 1]]))


def photograph(picture, side, cam, size, rnd, blur=0.7, noise=3.0):
    """What a camera sees: tilted, brighter on one side, a little blurred and noisy."""
    if side == "bottom":                      # the real bottom is the mirror image of the drawing
        picture = picture.transpose(Image.FLIP_LEFT_RIGHT)
    to_px = np.array([[PP, 0, EDGE * PP], [0, PP, EDGE * PP], [0, 0, 1]])
    M = to_px @ np.linalg.inv(cam)
    M = M / M[2, 2]
    im = picture.transform(size, Image.PERSPECTIVE, tuple(M.flatten()[:8]), Image.BICUBIC, fillcolor=(172, 166, 158))
    im = im.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(im, np.float32)
    y, x = np.mgrid[-1:1:size[1] * 1j, -1:1:size[0] * 1j].astype(np.float32)
    ang = rnd.uniform(0, 2 * math.pi)
    light = rnd.uniform(0.88, 1.12) * (1 + 0.16 * (x * math.cos(ang) + y * math.sin(ang)) - 0.08 * (x * x + y * y))
    cast = rnd.uniform(0.965, 1.035, 3).astype(np.float32)
    a = a * light[..., None] * cast + rnd.normal(0, noise, a.shape).astype(np.float32)
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def mirror_x(side, x):
    return BW - x if side == "bottom" else x


def take_photos(folder, mask="green", seed=1, closeups=9):
    """Write the photos. Returns where each was taken from: {file: (side, camera matrix)}."""
    rnd = np.random.default_rng(seed)
    os.makedirs(folder, exist_ok=True)
    taken = {}

    def shoot(name, cam, size, quality):
        photograph(pic, side, cam, size, rnd).save(os.path.join(folder, name), quality=quality)
        taken[name] = (side, cam.tolist())
    for side in ("top", "bottom"):
        pic = draw_side(side, mask, seed)
        size = (1800, 1400)
        cam = camera(BW / 2, BH / 2, 36.0, rnd.uniform(-2.5, 2.5), rnd.uniform(-0.0012, 0.0012, 2), size)
        shoot("whole-%s.jpg" % side, cam, size, 92)
        n = int(math.ceil(math.sqrt(closeups)))
        for k in range(closeups):
            c, r = k % n, k // n
            size = (1500, 1125)
            x = 8.0 + c * (BW - 16.0) / max(1, n - 1) + rnd.uniform(-1, 1)
            y = 6.5 + r * (BH - 13.0) / max(1, math.ceil(closeups / n) - 1) + rnd.uniform(-1, 1)
            deg = rnd.uniform(-9, 9) + (180 if k % 4 == 3 else 0)
            cam = camera(mirror_x(side, x), y, rnd.uniform(48, 58), deg, rnd.uniform(-0.0012, 0.0012, 2), size)
            shoot("%s-%02d.jpg" % (side, k + 1), cam, size, 90)
    return taken


# ------------------------------------------------------------------ the files

def truth(photos=None):
    t = tracks()
    return dict(
        width_mm=BW, height_mm=BH, hole_mm=HOLE_D, holes=HOLES, pads=pads(),
        vias=[dict(x=x, y=y, net=net) for net, k in t.items() for x, y in k["vias"]],
        testpads=[dict(ref=r, side=s, x=x, y=y, dia=dia) for r, s, x, y, dia, _ in TESTPADS],
        parts=[dict(ref=p["ref"], side=p["side"], x=p["x"], y=p["y"], w=p["w"], h=p["h"], look=p["look"]) for p in parts()],
        nets={net: names.split() for net, names in NETS.items()}, photos=photos or {})


FOOTPRINTS = {
    "J1": ("Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical", "1:U,6:D", "header"),
    "U1": ("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "1:TL", "DEMO 8A"),
    "U2": ("Package_SO:TSSOP-14_4.4x5mm_P0.65mm", "1:TL", "DEMO 14B"),
}


def write_lists(data):
    """The three named parts, in the form export_kicad.py reads and writes them."""
    named = [p for p in parts() if p["ref"] in FOOTPRINTS]
    known = {("U1", "8"): "VCC", ("U1", "4"): "GND", ("U2", "14"): "VCC", ("U2", "7"): "GND"}

    def table(name, head, rows):
        with open(os.path.join(data, name), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(head)
            w.writerows(rows)
    table("placement.csv", ["ref", "footprint", "x_mm", "y_mm", "side", "orient", "value"],
          [[p["ref"], FOOTPRINTS[p["ref"]][0], p["x"], p["y"], p["side"], FOOTPRINTS[p["ref"]][1], FOOTPRINTS[p["ref"]][2]]
           for p in named])
    table("netmap.csv", ["net", "ref", "pin"], [[net, ref, pin] for (ref, pin), net in known.items()])
    boxes, pins = [], []
    for p in named:
        x0, x1 = min(q[1] - q[3] / 2 for q in p["pins"]), max(q[1] + q[3] / 2 for q in p["pins"])
        x0, x1 = min(x0, p["x"] - p["w"] / 2), max(x1, p["x"] + p["w"] / 2)
        boxes.append([p["ref"], p["side"]] + ["%.2f" % v for v in (x0, p["y"] - p["h"] / 2, x1, p["y"] + p["h"] / 2)])
        for num, x, y, w, h in p["pins"]:
            pins.append([p["ref"], num, "both" if p["look"] == "header" else p["side"]] + ["%.3f" % v for v in (x, y, w, h, p["x"], p["y"])]
                        + [known.get((p["ref"], num), ""), ""])
    table("known-parts.csv", ["ref", "side", "x0_mm", "y0_mm", "x1_mm", "y1_mm"], boxes)
    table("known-pads.csv", ["ref", "pad", "side", "x_mm", "y_mm", "w_mm", "h_mm", "part_x_mm", "part_y_mm", "net", "function"], pins)


def make(folder, mask="green", seed=1, closeups=9, photos=True):
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    with open(os.path.join(folder, "board.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "demo board", "width_mm": BW, "height_mm": BH, "closeup_px_per_mm": [44, 64]}, fh, indent=2)
        fh.write("\n")
    write_lists(os.path.join(folder, "data"))
    taken = take_photos(os.path.join(folder, "photos"), mask, seed, closeups) if photos else {}
    with open(os.path.join(folder, "truth.json"), "w", encoding="utf-8") as fh:
        json.dump(truth(taken), fh, indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="the project folder to make")
    ap.add_argument("--mask", choices=sorted(MASKS), default="green", help="colour of the solder mask")
    ap.add_argument("--seed", type=int, default=1, help="another number gives other photos of the same board")
    a = ap.parse_args()
    if os.path.exists(os.path.join(a.folder, "board.json")):
        sys.exit("%s already holds a project: choose another folder" % a.folder)
    make(a.folder, a.mask, a.seed)
    print("The demo board is in %s: 2 photos of a whole side and %d close-ups." % (a.folder, 18))
    print("Next: go into that folder and run  run_steps.py  (every step), then  review_tool.py  (the editor)")


if __name__ == "__main__":
    main()
