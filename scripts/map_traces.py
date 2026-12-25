"""Follow the copper on both sides and write what seems to be connected (experimental).

Copper under the solder mask looks a little lighter than bare board. copper.py separates the two, and
trace_graph.py works out which pad each trace ends at and which traces a via joins. This script writes the
result down and draws it.

Usage (from your project folder):
  python map_traces.py

Reads   maps/top-grid.jpg, bottom-grid.jpg, data/outline.csv, the checked lists from find_features.py, and, if
        present, data/known-pads.csv (chip pins; export_kicad.py writes it) and data/probes.csv (multimeter
        readings: they win over the picture)
Writes  maps/top-copper.jpg, bottom-copper.jpg   the map with each net tinted its own colour
        data/nets-auto.csv                       every pad with its net number, and how sure it is (0 to 1)
        data/loose-ends.csv                      traces that stop where nothing was found

Be honest with yourself about the result. The copper pictures are good enough to follow a trace by eye. The net
list is a guess from a picture: it cannot see copper under a part or inside the board. Name a few nets you are
sure of in data/netmap.csv and the self-check tells you whether it got those right. Measure what matters.

Needs Pillow and numpy only.
"""

import argparse
import colorsys
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
import copper as C  # noqa: E402
import find_features as F  # noqa: E402
import trace_graph as G  # noqa: E402


def how_clear(clear):
    """In words: how well copper and bare board can be told apart on one side."""
    if clear >= G.PLAIN:
        return "plain to see"
    return ("hard to tell apart: the light is uneven or the photos are not sharp. Expect missing and wrong connections here.\n"
            "        Better: photograph this side again with soft light from all round (no lamp shining back from the board)")


def write_nets(g, nets):
    table = []
    for k, net in enumerate(nets, 1):
        alone = len(net["names"]) < 2
        for s in net["spots"]:
            if s.kind == "via":
                continue
            sure = max((v for n, v in G.reach(g, s.node).items() if n in g.by_node and n != s.node
                        and g.by_node[n].kind != "via"), default=0.0)
            table.append([s.name, s.ref, s.pin, "both" if len(s.sides) > 1 else s.sides[0], "%.2f" % s.x, "%.2f" % s.y,
                          k, "" if alone else "%.2f" % sure, s.net])
    table.sort(key=lambda r: G.in_order(r[0]))
    BD.write_rows("nets-auto.csv", ["name", "ref", "pad", "side", "x_mm", "y_mm", "net_auto", "sure", "known_net"], table)
    BD.write_rows("loose-ends.csv", ["side", "x_mm", "y_mm"], [[e["side"], "%.2f" % e["x"], "%.2f" % e["y"]] for e in g.loose])
    return table


def draw(g, nets):
    """The block map in grey, with each net in a colour of its own and copper that leads to no pad in white."""
    colours = np.full((g.total + 1, 3), 225, np.float32)
    k = 0
    for net in nets:
        if not net["names"]:
            continue
        rgb = colorsys.hsv_to_rgb((k * 0.61803) % 1, 0.62 + 0.3 * (k % 2), 1.0)
        colours[[n for n in net["nodes"] if n <= g.total]] = np.array(rgb) * 255
        k += 1
    for side in G.SIDES:
        lab = g.labels[side]
        base = np.asarray(C.picture(side, F.map_path(side)), np.float32)
        out = np.where((lab > 0)[..., None], 0.35 * base + 0.65 * colours[lab], 0.4 * base)
        Image.fromarray(out.astype("uint8")).save(os.path.join(BD.MAPS, "%s-copper.jpg" % side), quality=86)


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    g = G.build()
    nets = G.nets(g)
    for side in G.SIDES:
        n = sum(s == side for s in g.side_of.values())
        print("%s: %d pieces of copper; copper and bare board are %s" % (side, n, how_clear(g.clear[side])))
    table = write_nets(g, nets)
    draw(g, nets)
    joined = [n for n in nets if len(n["names"]) > 1]
    print("%d of %d pads are joined to another pad, in %d nets; %d ends lead to nothing (data/loose-ends.csv)"
          % (sum(len(n["names"]) for n in joined), len(table), len(joined), len(g.loose)))
    if g.before:
        print("%d multimeter readings used, %d of them corrected the picture"
              % (len(g.before), len({c["id"] for c in g.cuts}) + sum(k[1] == "measured" for v in g.links.values() for k in v) // 2))
    check = G.self_check(g)
    if not check:
        print("SELF-CHECK not possible: name at least two nets you are sure of (for example VDD and GND on a chip's\n"
              "power pins) in data/netmap.csv and run export_kicad.py again. Without it the result is unchecked.")
        return
    for net, (most, of) in sorted(check["split"].items()):
        print("self-check, known net %s: %d of %d pads together" % (net, most, of))
    for a, b in check["mixed"]:
        print("self-check: %s and %s are joined, and should not be" % (a, b))
    print({"passed": "SELF-CHECK PASSED: the nets you named fit",
           "incomplete": "SELF-CHECK INCOMPLETE: no two known nets are joined, but some connections were not found",
           "failed": "SELF-CHECK FAILED: nets that must be apart are joined. Do not use the list as it is"}[check["verdict"]])


if __name__ == "__main__":
    main()
