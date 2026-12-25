"""Where to put the meter, in which order, and what the values say about the traces.

The editor uses this: Measure, then "Make a List". What you write down there is kept in data/measurements.csv:
  what       ohm (resistance), diode (diode test), dc and ac (volts), amp (current), hz (frequency),
             wave (oscilloscope: volts from the lowest to the highest point)
  side, x_mm, y_mm, label                    where the red lead goes
  ref_side, ref_x_mm, ref_y_mm, ref_label    where the black lead goes
  expected   what you expect: a number, or >5 or <0.1. May be empty
  value      what you measured, in volts, ohms, amps or hertz; OL when the meter shows "over limit"
             (nothing gets through). Empty: still to do
  note, time

The list goes by the names of nets and pins (data/netmap.csv, data/pinouts.csv, data/pins/), so it is as good as
those. The order is the usual one for a board nobody knows: first the resistance from each supply to ground with the
power off, because a short can destroy more once the power is on; then the current; then the supplies; then the rest.
"""

import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trace_graph as G  # noqa: E402

FIELDS = ["id", "what", "side", "x_mm", "y_mm", "label", "ref_side", "ref_x_mm", "ref_y_mm", "ref_label", "expected", "value",
          "note", "time"]
WHAT = ("ohm", "diode", "dc", "ac", "amp", "hz", "wave")

GROUND = re.compile(r"(?:[ADPS]?GND[AD]?|A?VSSA?|0V)", re.I)
SUPPLY = re.compile(r"\+?\d+(?:\.\d+)?V\d*|(?:[ADP]|IO|PLL)?V(?:CC|DD|BAT|BUS|IN|OUT|SYS|REG|REF|PP|MOT)(?:IO|A|\d+)?|V?BATT?\+?", re.I)
SIGNAL = re.compile(r"X?TAL\d?|XT(?:AL)?(?:IN|OUT|\d)|OSC\d?|CLK(?:IN|OUT)?|SCLK?|SCK|SCL|SDA|MOSI|MISO|TXD?|RXD?", re.I)
VOLTS = re.compile(r"(?<![A-Z\d.])(\d+)(?:\.(\d+))?V(\d*)(?![A-Z])", re.I)
TOUCH = {"testpad": 0, "pad": 1, "socket": 1, "end": 2, "pin": 3, "via": 4}         # the easiest to touch first


def kind(name):
    """ground, supply, signal, or nothing for a name that does not say."""
    words = [w for w in re.split(r"[/_ ,()]+", name.strip()) if w]
    if any(GROUND.fullmatch(w) for w in words):
        return "ground"
    if any(SUPPLY.fullmatch(w) for w in words):
        return "supply"
    # a pin of a processor can have ten uses, and its name lists them all: that says nothing about this board
    return "signal" if words and "/" not in name and SIGNAL.fullmatch(words[0]) else ""


def expected(names):
    """The voltage the names give away: 3V3 is 3.3 volts, VCC could be anything."""
    found = set()
    for name in names:
        for whole, part, after in VOLTS.findall("" if kind(name) == "ground" else name.replace("_", " ")):
            found.add(float("%s.%s" % (whole, part or after or "0")))
    return "%g" % found.pop() if len(found) == 1 else ""


def _touch(s):
    return (TOUCH["socket" if s.kind == "pin" and len(s.sides) == 2 else s.kind], -s.w * s.h, G.in_order(s.name))


def _names(s, functions):
    return [n for n in (s.net, functions.get((s.ref, s.pin), "")) if n]


def _groups(g, functions):
    """[(kind, names, spots)]: every net, and what its names say. A supply that the picture joins to ground is taken
    apart: only the pins with a name are sure then."""
    out = []
    for net in G.nets(g):
        said = {s.name: _names(s, functions) for s in net["spots"]}
        kinds = {kind(n) for names in said.values() for n in names} - {""}
        if {"ground", "supply"} <= kinds:
            for s in net["spots"]:
                own = next((k for k in map(kind, said[s.name]) if k), "")
                if own:
                    out.append((own, said[s.name], [s]))
            continue
        what = next((k for k in ("ground", "supply", "signal") if k in kinds), "")
        out.append((what, sorted({n for names in said.values() for n in names}), net["spots"]))
    return out


def plan(g, functions, ground=None):
    """The places to measure, in order. functions: {(part, pin): name from the datasheet}. ground: where the black lead
    goes, when no ground is known: dict(side, x, y, label)."""
    groups = _groups(g, functions)
    grounds = [s for what, _, spots in groups if what == "ground" for s in spots]
    black = {}
    for side in G.SIDES:
        here = [s for s in grounds if side in s.sides]
        if here:
            s = min(here, key=_touch)
            black[side] = dict(side=side, x=s.x, y=s.y, label=s.name)
    if ground:
        black = {side: ground for side in G.SIDES}
    if not black:
        return dict(ok=False, need="ground", reason="No ground is known yet. Click a ground point for the black lead: the metal round a screw "
                    "hole, the shell of a socket, the minus of the battery. Or name one in data/netmap.csv.")
    rows = []

    def add(what, spot, note, expect=""):
        side = next((s for s in spot.sides if s in black), spot.sides[0])
        b = black.get(side) or next(iter(black.values()))
        rows.append(dict(what=what, side=side, x_mm=round(spot.x, 3), y_mm=round(spot.y, 3), label=spot.name, ref_side=b["side"],
                         ref_x_mm=round(b["x"], 3), ref_y_mm=round(b["y"], 3), ref_label=b["label"], expected=expect, note=note))

    best = [(what, names, min(spots, key=_touch), spots) for what, names, spots in groups]
    best.sort(key=lambda q: G.in_order(q[2].name))
    supplies = [q for q in best if q[0] == "supply"]
    for _, names, spot, _ in supplies:
        add("ohm", spot, "%s to ground: is there a short?" % " / ".join(names), ">5")
    sockets = [(names, s) for _, names, _, spots in supplies for s in spots if s.kind == "pin" and len(s.sides) == 2]
    if sockets:
        names, spot = min(sockets, key=lambda q: _touch(q[1]))
        add("amp", spot, "What the whole board takes, if the power comes in here")
    for _, names, spot, _ in supplies:
        add("dc", spot, "The supply %s" % " / ".join(names), expected(names))
    for what, names, spot, spots in best:
        if what == "signal":
            add("wave", spot, "The signal %s" % " / ".join(names))
        elif what == "" and any(s.kind == "testpad" for s in spots):
            add("dc", min((s for s in spots if s.kind == "testpad"), key=_touch), "A test pad: the maker measures here too")
    if not rows:
        return dict(ok=False, reason="No supply, signal or test pad is known yet. Name the supply pins in data/netmap.csv, "
                    "or measure any point yourself.")
    return dict(ok=True, rows=rows)


def _node(g, side, x, y):
    if not side:
        return 0
    x, y = float(x), float(y)
    here = [s for s in g.spots if side in s.sides and s.gap(side, np.float64(x), np.float64(y)) <= 0.05]
    return min(here, key=lambda s: abs(s.x - x) + abs(s.y - y)).node if here else G.node_at(g, side, x, y)


def conflicts(g, rows):
    """One trace has one voltage. Two points the traces join, with different ones, tell of a wrong or a broken trace."""
    seen, out = [], []
    for r in rows:
        try:
            volts = float(r["value"]) if r["what"] == "dc" else None
        except ValueError:                        # still to do, or over limit
            volts = None
        node = _node(g, r["side"], r["x_mm"], r["y_mm"]) if volts is not None else 0
        if not node:
            continue
        black = _node(g, r["ref_side"], r["ref_x_mm"], r["ref_y_mm"])
        other = next((q for q in seen if node in q["net"] and (q["ref"] == r["ref_label"] or black in q["ground"])), None)
        if other is None:
            seen.append(dict(ref=r["ref_label"], ground=set(G.reach(g, black)) if black else set(), net=set(G.reach(g, node)), volts=volts, label=r["label"]))
        elif abs(volts - other["volts"]) > max(0.15, 0.08 * max(abs(volts), abs(other["volts"]))):
            out.append(dict(side=r["side"], x=float(r["x_mm"]), y=float(r["y_mm"]), text="%s (%g V) and %s (%g V) are joined in the "
                            "picture, but one trace has one voltage. The connection is wrong, or it is broken on the board." % (
                                other["label"], other["volts"], r["label"], volts)))
    return out
