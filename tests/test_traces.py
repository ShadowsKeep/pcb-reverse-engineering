"""What is joined to what: copper drawn as a plain picture, so the answer is known."""

import unittest

import numpy as np
from PIL import Image, ImageDraw

from base import Project


class Drawn(Project):
    """A 20 x 15 mm board. Pads are given as (ref, pin, x, y, net), traces as lists of points in mm."""

    def setUp(self):
        super().setUp()
        self.G = self.load("trace_graph")

    def px(self, v):
        return (v + 2) * self.G.PP

    def picture(self, lines, width=0.2):
        G = self.G
        im = Image.new("L", (int(24 * G.PP), int(19 * G.PP)), 0)
        d = ImageDraw.Draw(im)
        for pts in lines:
            d.line([(self.px(x), self.px(y)) for x, y in pts], fill=255, width=int(round(width * G.PP)), joint="curve")
        return np.asarray(im) > 0

    def model(self, pads, top=(), bottom=(), vias=(), hidden=(), readings=(), width=0.2, clear=9):
        G = self.G
        g = G.Graph()
        known = [dict(ref=r, pad=p, side="top", x_mm=x, y_mm=y, w_mm=0.6, h_mm=0.6, net=net) for r, p, x, y, net in pads]
        final = []
        for k, (x, y) in enumerate(vias, 1):
            final += [dict(id="%sv%d" % (s[0], k), side=s, kind="via", x=x, y=y, w=0.62, h=0.62, body="") for s in G.SIDES]
        g.spots = G.spots(final, known)
        copper = {"top": self.picture(top, width), "bottom": self.picture(bottom, width)}
        bare = {}
        for side in G.SIDES:
            bare[side] = ~copper[side]
            g.clear[side] = clear
        for x0, y0, x1, y1 in hidden:             # print: nothing can be said there
            win = (slice(int(self.px(y0)), int(self.px(y1))), slice(int(self.px(x0)), int(self.px(x1))))
            copper["top"] = copper["top"].copy()
            copper["top"][win] = bare["top"][win] = False
        G.connect(g, copper, None, bare)
        G.apply_readings(g, list(readings))
        self.g = g
        return g

    def together(self, *names):
        nets = [set(n["names"]) for n in self.G.nets(self.g)]
        return any(set(names) <= n for n in nets)

    A, B, C, D = ("U1", "1", 3, 3, ""), ("U2", "1", 9, 3, ""), ("U1", "2", 3, 8, ""), ("U2", "2", 9, 8, "")


class Traces(Drawn):
    def test_a_trace_joins_the_pads_at_its_two_ends(self):
        self.model([self.A, self.B, self.C, self.D], [[(3, 3), (9, 3)], [(3, 8), (9, 8)]])
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        self.assertTrue(self.together("U1 pin 2", "U2 pin 2"))
        self.assertFalse(self.together("U1 pin 1", "U1 pin 2"))

    def test_a_trace_that_passes_close_by_a_pad_is_not_joined_to_it(self):
        pad = ("U3", "1", 6, 3.55, "")            # its edge is 0.15 mm from the trace, a usual gap
        self.model([self.A, self.B, pad], [[(3, 3), (9, 3)]])
        self.assertFalse(self.together("U1 pin 1", "U3 pin 1"))

    def test_a_very_short_trace_between_two_pads_joins_them(self):
        near = ("U3", "1", 3.85, 3, "")           # 0.25 mm of board between the two pads, copper in the middle of it
        self.model([self.A, near], [[(3.36, 3), (3.49, 3)]], width=0.15)
        self.assertTrue(self.together("U1 pin 1", "U3 pin 1"))

    def test_a_speck_beside_one_pad_does_not_reach_the_next(self):
        near = ("U3", "1", 3.96, 3, "")           # the speck touches one pad and ends well before the other
        self.model([self.A, near], [[(3.36, 3), (3.49, 3)]], width=0.15)
        self.assertFalse(self.together("U1 pin 1", "U3 pin 1"))

    def test_a_lonely_pad_is_joined_to_a_trace_that_ends_beside_it_only(self):
        alone = ("U3", "1", 6, 3.49, "")          # its edge is 0.09 mm from the trace: too near to say
        self.model([self.A, self.B, alone], [[(3, 3), (9, 3)]])
        self.assertFalse(self.together("U1 pin 1", "U3 pin 1"), "the trace goes past")
        self.model([self.A, alone], [[(3, 3), (6.1, 3)]])
        self.assertTrue(self.together("U1 pin 1", "U3 pin 1"), "the trace ends there")

    def test_two_traces_side_by_side_stay_apart(self):
        a, b = ("U1", "1", 3, 3, ""), ("U1", "2", 3, 3.9, "")
        c, d = ("U2", "1", 9, 3, ""), ("U2", "2", 9, 3.9, "")
        self.model([a, b, c, d], [[(3, 3), (4, 3.3), (8, 3.3), (9, 3)], [(3, 3.9), (4, 3.62), (8, 3.62), (9, 3.9)]])
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        self.assertTrue(self.together("U1 pin 2", "U2 pin 2"))
        self.assertFalse(self.together("U1 pin 1", "U1 pin 2"))

    def test_a_via_joins_the_two_sides(self):
        self.model([self.A, self.B], [[(3, 3), (5, 6)], [(7, 6), (9, 3)]], [[(5, 6), (7, 6)]], [(5, 6), (7, 6)])
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))

    def test_a_via_seen_on_one_side_only_does_not_join_the_other(self):
        """It goes through the board, so the other side shows it too, unless a part lies on it."""
        def look(also=(), known=()):
            G = self.G
            g = G.Graph()
            pads = [dict(ref=r, pad="1", side=s, x_mm=x, y_mm=3, w_mm=0.6, h_mm=0.6, net="") for r, s, x in (("U1", "top", 3), ("U2", "bottom", 9))]
            final = [dict(id="tv1", side="top", kind="via", x=6, y=3, w=0.62, h=0.62, body="")] + list(also)
            g.spots = G.spots(final, pads, known)
            copper = {"top": self.picture([[(3, 3), (6, 3)]]), "bottom": self.picture([[(6, 3), (9, 3)]])}
            for side in G.SIDES:
                g.clear[side] = 9
            G.connect(g, copper, None, {s: ~copper[s] for s in G.SIDES})
            self.g = g
            return self.together("U1 pin 1", "U2 pin 1")
        self.assertFalse(look())
        self.assertTrue(look(also=[dict(id="bv1", side="bottom", kind="via", x=6.1, y=3, w=0.62, h=0.62, body="")]))
        self.assertTrue(look(known=[dict(ref="U9", side="bottom", x0_mm=5, y0_mm=2, x1_mm=7, y1_mm=4)]), "a chip lies on the other end")
        part = dict(id="bc1", side="bottom", kind="part", x=6, y=3, w=2, h=2, body="", axis="", middle=0.0, of="", note="")
        self.assertTrue(look(also=[part]), "a small part lies on the other end")

    def test_a_trace_across_a_block_edge_is_one_trace(self):
        self.model([("U1", "1", 7, 5, ""), ("U2", "1", 13, 5, "")], [[(7, 5), (13, 5)]])
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))

    def test_a_trace_goes_on_under_a_printed_letter_but_not_across_bare_board(self):
        ends = [self.A, self.B]
        self.model(ends, [[(3, 3), (9, 3)]], hidden=[(5.6, 2.6, 6.4, 3.4)])
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        self.model(ends, [[(3, 3), (5.6, 3)], [(6.4, 3), (9, 3)]])
        self.assertFalse(self.together("U1 pin 1", "U2 pin 1"))

    def test_a_ragged_edge_under_a_letter_does_not_reach_the_trace_beside_it(self):
        side = [(3, 8), (4, 8), (4.5, 3.5), (7.5, 3.5), (8, 8), (9, 8)]         # runs 0.3 mm beside the other for a while
        self.model([self.A, self.B, self.C, self.D], [[(3, 3), (9, 3)], side, [(6, 3), (6, 3.24)]], hidden=[(5.7, 3.24, 6.3, 3.4)])
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        self.assertTrue(self.together("U1 pin 2", "U2 pin 2"))
        self.assertFalse(self.together("U1 pin 1", "U1 pin 2"))

    def test_an_end_that_leads_nowhere_is_listed(self):
        self.model([self.A], [[(3, 3), (6, 3)]])
        self.assertEqual(len(self.g.loose), 1)
        self.assertAlmostEqual(self.g.loose[0]["x"], 6, delta=0.15)

    def test_in_poor_light_a_trace_under_print_is_a_doubt_and_not_joined(self):
        letter = [(5.6, 2.6, 6.4, 3.4)]
        self.model([self.A, self.B], [[(3, 3), (9, 3)]], hidden=letter)
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        self.assertEqual(self.G.doubts(self.g), [])
        self.model([self.A, self.B], [[(3, 3), (9, 3)]], hidden=letter, clear=5)
        self.assertFalse(self.together("U1 pin 1", "U2 pin 1"))
        said = self.G.doubts(self.g)
        self.assertEqual(len(said), 1, said)
        self.assertIn("print", said[0]["text"])
        self.assertIn("U1 pin 1", said[0]["text"])
        self.assertIn("U2 pin 1", said[0]["text"])
        self.assertAlmostEqual(said[0]["x"], 6, delta=0.3)

    def test_in_poor_light_no_connection_is_called_sure(self):
        way = [[(3, 3), (9, 3)]]
        g = self.model([self.A, self.B], way)
        self.assertGreater(self.G.reach(g, self.G.nets(g)[0]["spots"][0].node)[self.G.nets(g)[0]["spots"][1].node], 0.9)
        g = self.model([self.A, self.B], way, clear=5)
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        self.assertLessEqual(self.G.reach(g, self.G.nets(g)[0]["spots"][0].node)[self.G.nets(g)[0]["spots"][1].node], 0.75)
        g = self.model([self.A, self.B], [], clear=5, readings=[self.reading(self.A, self.B, "connected", "p1")])
        self.assertGreater(self.G.reach(g, self.G.nets(g)[0]["spots"][0].node)[self.G.nets(g)[0]["spots"][1].node], 0.9, "the meter does not mind the light")

    def test_a_pad_nothing_leads_to_is_named_with_the_via_beside_it(self):
        beside = ("U3", "1", 6, 3, "")
        g = self.model([self.A, self.B, beside], [[(3, 3), (3, 8)], [(9, 3), (9, 8)]], vias=[(6.75, 3)])
        said = [d["text"] for d in self.G.doubts(g)]
        self.assertEqual(len(said), 1, said)
        self.assertIn("U3 pin 1", said[0])
        self.assertIn("via at 6.8, 3.0", said[0])
        self.assertEqual(self.G.doubts(self.model([self.A, self.B], [[(3, 3), (9, 3)]])), [])

    def reading(self, a, b, result, id_="p1"):
        return dict(id=id_, a_side="top", a_x_mm=str(a[2]), a_y_mm=str(a[3]), b_side="top", b_x_mm=str(b[2]), b_y_mm=str(b[3]),
                    result=result, a_label="", b_label="")

    def test_a_reading_that_beeps_joins_what_the_picture_did_not(self):
        g = self.model([self.A, self.B], [], readings=[self.reading(self.A, self.B, "connected")])
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        got = self.G.check_probes(g, [self.reading(self.A, self.B, "connected")])
        self.assertEqual((got["agree"], got["disagree"]), (0, 1))

    def test_a_silent_reading_cuts_the_thin_bridge_and_not_a_trace(self):
        pads = [self.A, self.B, self.C, self.D]
        lines = [[(3, 3), (9, 3)], [(3, 8), (9, 8)]]
        joined = self.picture(lines) | self.picture([[(6, 3), (6, 8)]], 0.08)     # two traces and a thin false bridge
        self.picture = lambda lines, width: joined if lines else np.zeros_like(joined)
        self.model(pads, lines)
        self.assertTrue(self.together("U1 pin 1", "U1 pin 2"))
        g = self.model(pads, lines, readings=[self.reading(self.A, self.C, "open")])
        self.assertFalse(self.together("U1 pin 1", "U1 pin 2"))
        self.assertTrue(self.together("U1 pin 1", "U2 pin 1"))
        self.assertTrue(self.together("U1 pin 2", "U2 pin 2"))
        self.assertEqual(g.unsolved, [])
        self.assertAlmostEqual(g.cuts[0]["x"], 6, delta=0.2)

    def test_two_readings_that_contradict_each_other_are_named(self):
        both = [self.reading(self.A, self.B, "connected", "p1"), self.reading(self.A, self.B, "open", "p2")]
        g = self.model([self.A, self.B], [], readings=both)
        self.assertEqual(g.unsolved, ["p2"])

    def test_the_self_check_fails_when_two_known_nets_touch(self):
        a, b = ("U1", "1", 3, 3, "VCC"), ("U2", "1", 9, 3, "GND")
        self.assertEqual(self.G.self_check(self.model([a, b], [[(3, 3), (9, 3)]]))["verdict"], "failed")
        self.assertEqual(self.G.self_check(self.model([a, b], [[(3, 3), (5, 3)]]))["verdict"], "passed")
        again = ("U3", "1", 9, 8, "VCC")          # the same net, and no trace was found to it: missed, not wrong
        self.assertEqual(self.G.self_check(self.model([a, b, again], [[(3, 3), (5, 3)]]))["verdict"], "incomplete")

    def test_nets_named_by_your_own_readings_do_not_count_as_a_check(self):
        """export_kicad.py names measured groups MEAS1, MEAS2...: they fit by themselves, so they prove nothing."""
        pads = [("U1", "1", 3, 3, "MEAS1"), ("U2", "1", 9, 3, "MEAS1"), ("U1", "2", 3, 8, "MEAS2"), ("U2", "2", 9, 8, "MEAS2")]
        g = self.model(pads, [[(3, 3), (9, 3)], [(3, 8), (9, 8)]])
        self.assertIsNone(self.G.self_check(g))


class Lines(Project):
    def test_an_end_is_walked_back_round_a_corner(self):
        """The direction of an end comes from the pixels behind it, so the walk must not stop at a step in the line."""
        S = self.load("shapes")
        drawn = ["......@.................",
                 ".......@................",
                 "........@...............",
                 ".........@..............",
                 "..........@.............",
                 "...........@............",
                 "............@...........",
                 "............@@@@........",
                 "................@.......",
                 "........................"]
        lines = np.array([[c == "@" for c in row] for row in drawn])
        ends = {(y, x): len(path) for y, x, _, _, path in S.line_ends(lines, 9)}
        self.assertEqual(ends, {(0, 6): 10, (8, 16): 10})


class Light(Project):
    def test_the_net_list_warns_when_the_light_is_poor(self):
        m = self.load("map_traces")
        self.assertIn("plain", m.how_clear(9.3))
        self.assertIn("uneven", m.how_clear(5.5))
        self.assertIn("photograph", m.how_clear(5.5))


if __name__ == "__main__":
    unittest.main()
