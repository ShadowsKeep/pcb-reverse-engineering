"""Vias: found on a drawn picture, print is not taken for one, and a missed partner on the other side is suggested."""

import csv
import math
import os
import unittest

from PIL import Image, ImageDraw

from base import Project, run

PP = 40
MASK, RING, HOLE, PRINT = (20, 90, 45), (205, 200, 190), (12, 14, 12), (235, 235, 235)


def board(w=20, h=15):
    im = Image.new("RGB", ((w + 4) * PP, (h + 4) * PP), (90, 90, 90))
    d = ImageDraw.Draw(im)
    d.rectangle((2 * PP, 2 * PP, (w + 2) * PP, (h + 2) * PP), fill=MASK)
    return im, d


def disc(d, x, y, dia, colour):
    x, y, r = (x + 2) * PP, (y + 2) * PP, dia / 2 * PP
    d.ellipse((x - r, y - r, x + r, y + r), fill=colour)


def via(d, x, y):
    disc(d, x, y, 0.62, RING)
    disc(d, x, y, 0.3, HOLE)


class Vias(Project):
    def project(self, top, bottom, white=()):
        self.write("data/outline.csv", "x_mm,y_mm\n0,0\n20,0\n20,15\n0,15\n")
        for side, vias in (("top", top), ("bottom", bottom)):
            im, d = board()
            for x, y in vias:
                via(d, x, y)
            if side == "top":
                for x0, y0, x1, y1 in white:
                    d.line([((v + 2) * PP) for v in (x0, y0, x1, y1)], fill=PRINT, width=int(0.15 * PP))
            os.makedirs(self.path("maps"), exist_ok=True)
            os.makedirs(self.path("work"), exist_ok=True)
            im.save(self.path("maps", side + "-grid.jpg"), quality=95)
            im.resize((24 * 30, 19 * 30), Image.LANCZOS).save(self.path("work", "flat-%s.jpg" % side), quality=95)

    def found(self, side):
        F = self.load("find_features")
        return [(f["x"], f["y"]) for f in F.detect(side) if f["kind"] == "via"]

    def test_vias_are_found_and_the_corner_of_a_printed_box_is_not_one(self):
        real = [(4, 4), (9.5, 7.2), (15, 11)]
        box = [(5.5, 9, 7, 9), (7, 9, 7, 12), (7, 12, 5.5, 12), (5.5, 12, 5.5, 9)]
        self.project(real, real, box)
        got = self.found("top")
        self.assertEqual(len(got), 3, got)
        for x, y in real:
            self.assertLess(min(math.hypot(x - a, y - b) for a, b in got), 0.1)

    def test_a_printed_letter_o_in_a_shadow_is_not_a_via(self):
        self.project([(4, 4)], [(4, 4)])
        im = Image.open(self.path("maps", "top-grid.jpg"))
        d = ImageDraw.Draw(im)
        dark = tuple(c // 2 for c in MASK)
        disc(d, 13, 9, 7, dark)                   # half as light there as the rest of the board
        disc(d, 13, 9, 0.62, PRINT)
        disc(d, 13, 9, 0.3, dark)
        im.save(self.path("maps", "top-grid.jpg"), quality=95)
        self.assertEqual([(round(x), round(y)) for x, y in self.found("top")], [(4, 4)])

    def names(self, *given, rows=()):
        """The final names of three parts and two test pads, after some corrections."""
        F = self.load("find_features")
        feats = [dict(id=i, side="top", kind="testpad" if i[1] == "p" else "part", x=x, y=5.0, w=1.0, h=1.0, body="", axis="",
                      middle=0.0, of="", note="") for i, x in (("tc1", 2.0), ("tc2", 5.0), ("tc3", 8.0), ("tp1", 3.0), ("tp2", 6.0))]
        said = []
        lists = F.final_lists(F.apply_review(feats, [dict(action="name", id=i, note=n) for i, n in given] + list(rows), say=said.append))
        return {f["source_id"]: f["id"] for k in lists for f in lists[k]}, " ".join(said)

    def test_a_name_given_by_hand_is_used_and_the_others_keep_theirs(self):
        self.assertEqual(self.names(("tc2", "R7"))[0], dict(tc1="X1", tc2="R7", tc3="X3", tp1="TP1", tp2="TP2"))
        # the printed TP1 is the second one found: the first gets a number nobody has
        self.assertEqual(self.names(("tp2", "TP1"))[0], dict(tc1="X1", tc2="X2", tc3="X3", tp1="TP3", tp2="TP1"))

    def test_a_correction_does_not_rename_the_other_parts(self):
        add = dict(action="add", side="top", kind="part", x_mm="1", y_mm="2", w_mm="1", h_mm="1", note="")
        got, _ = self.names(rows=[dict(action="remove", id="tc1"), dict(add, id="ta1"), dict(add, id="ta2", x_mm="0.5"),
                                  dict(action="retype", id="tp1", kind="part"), dict(action="retype", id="tc3", kind="part")])
        self.assertEqual(got, dict(tc2="X2", tc3="X3", ta1="X4", ta2="X5", tp1="X6", tp2="TP2"))

    def test_a_name_used_twice_is_told_and_given_once(self):
        got, said = self.names(("tc1", "R7"), ("tc2", "R7"))
        self.assertEqual((got["tc1"], got["tc2"]), ("R7", "X2"))
        self.assertIn("R7", said)

    def test_a_missed_partner_is_suggested_and_a_lone_via_is_named(self):
        self.project([(4, 4), (9.5, 7.2), (15, 11), (17, 3)], [(4, 4), (9.5, 7.2), (15, 11)])
        auto = "id,side,kind,x_mm,y_mm,w_mm,h_mm\n"
        auto += "".join("tv%d,top,via,%s,%s,0.62,0.62\n" % (i, x, y) for i, (x, y) in enumerate([(4, 4), (9.5, 7.2), (15, 11), (17, 3)], 1))
        auto += "bv1,bottom,via,4,4,0.62,0.62\nbv2,bottom,via,9.5,7.2,0.62,0.62\n"
        self.write("data/features-auto.csv", auto)
        code, text = run("suggest_vias.py", "--side", "bottom", "--out", self.path("s.csv"), project=self.folder)
        self.assertEqual(code, 0, text)
        with open(self.path("s.csv"), encoding="utf-8") as fh:
            got = list(csv.DictReader(fh))
        self.assertEqual([r["hint"] for r in got], ["tv3"])
        self.assertLess(math.hypot(float(got[0]["x_mm"]) - 15, float(got[0]["y_mm"]) - 11), 0.1)
        code, text = run("suggest_vias.py", "--side", "top", project=self.folder)
        self.assertIn("tv3 tv4", text)


if __name__ == "__main__":
    unittest.main()
