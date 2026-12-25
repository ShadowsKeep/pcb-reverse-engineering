"""The list of places to measure, and what the values say about the traces."""

import unittest

from base import Project
from test_traces import Drawn


class Names(Project):
    def test_ground_and_supplies_are_known_by_their_usual_names(self):
        M = self.load("measure")
        for name in ("GND", "AGND", "PGND", "VSS", "VSSA", "0V", "gnd", "GND/PAD"):
            self.assertEqual(M.kind(name), "ground", name)
        for name in ("VCC", "VDD", "AVDD", "VDD_IO", "3V3", "+5V", "VBAT", "VIN", "1V8", "VDDIO", "VOUT", "+12V", "VDD3"):
            self.assertEqual(M.kind(name), "supply", name)
        for name in ("CLK", "SCL", "SDA", "XTAL1", "OSC_IN", "TX", "MOSI"):
            self.assertEqual(M.kind(name), "signal", name)
        for name in ("", "PB3", "DRVIN1", "NRST", "OVP", "NC", "PA5/SCK/ADC5"):
            self.assertEqual(M.kind(name), "", name)

    def test_the_voltage_to_expect_comes_from_the_name_only(self):
        M = self.load("measure")
        for name, volts in (("3V3", "3.3"), ("+5V", "5"), ("VDD_1V8", "1.8"), ("+12V", "12"), ("3.3V", "3.3"), ("VCC", ""), ("VDD3", ""), ("0V", "")):
            self.assertEqual(M.expected([name]), volts, name)
        self.assertEqual(M.expected(["3V3", "5V"]), "", "two names that disagree say nothing")


class Plan(Drawn):
    """U1: pin 1 is VCC, pin 2 GND. J1 beside it, with the same two, and a signal pin."""
    U_VCC, U_GND = ("U1", "1", 3, 3, "3V3"), ("U1", "2", 3, 8, "GND")
    J_VCC, J_GND, J_SIG = ("J1", "1", 9, 3, ""), ("J1", "2", 9, 8, ""), ("J1", "3", 9, 12, "")
    TOP = [[(3, 3), (9, 3)], [(3, 8), (9, 8)]]

    def setUp(self):
        super().setUp()
        self.M = self.load("measure")

    def plan(self, pads, top, names=None, **more):
        return self.M.plan(self.model(pads, top), names or {}, **more)

    def test_first_ohms_without_power_then_volts(self):
        got = self.plan([self.U_VCC, self.U_GND, self.J_VCC, self.J_GND], self.TOP)
        self.assertTrue(got["ok"], got)
        self.assertEqual([r["what"] for r in got["rows"]], ["ohm", "dc"])
        ohm, dc = got["rows"]
        self.assertEqual((ohm["expected"], dc["expected"]), (">5", "3.3"))
        self.assertIn("pin 2", ohm["ref_label"])
        self.assertIn("pin 1", ohm["label"])
        self.assertEqual((ohm["side"], ohm["y_mm"]), ("top", 3))

    def test_the_current_is_measured_where_the_power_comes_in(self):
        g = self.model([self.U_VCC, self.U_GND, self.J_VCC], self.TOP)
        next(s for s in g.spots if s.name == "J1 pin 1").sides = ("top", "bottom")          # the pin of a socket
        rows = self.M.plan(g, {})["rows"]
        self.assertEqual([(r["what"], r["label"]) for r in rows], [("ohm", "J1 pin 1"), ("amp", "J1 pin 1"), ("dc", "J1 pin 1")])

    def test_a_piece_the_picture_did_not_join_is_measured_on_its_own(self):
        got = self.plan([self.U_VCC, ("U3", "1", 9, 3, "3V3"), self.U_GND], [])
        self.assertEqual([r["label"] for r in got["rows"] if r["what"] == "dc"], ["U1 pin 1", "U3 pin 1"])

    def test_a_name_from_the_datasheet_is_as_good_as_a_known_net(self):
        got = self.plan([("U1", "1", 3, 3, ""), ("U1", "2", 3, 8, "")], [], {("U1", "1"): "VDD", ("U1", "2"): "VSS"})
        self.assertEqual([(r["what"], r["label"], r["ref_label"]) for r in got["rows"]],
                         [("ohm", "U1 pin 1", "U1 pin 2"), ("dc", "U1 pin 1", "U1 pin 2")])

    def test_signals_are_for_the_oscilloscope(self):
        got = self.plan([self.U_GND, self.J_SIG], [], {("J1", "3"): "SCL"})
        self.assertEqual([(r["what"], r["label"]) for r in got["rows"]], [("wave", "J1 pin 3")])

    def test_a_supply_the_picture_joins_to_ground_is_measured_at_its_own_pin(self):
        got = self.plan([self.U_VCC, self.U_GND, self.J_VCC], [[(3, 3), (3, 8)], [(3, 3), (9, 3)]])
        self.assertEqual({(r["label"], r["ref_label"]) for r in got["rows"]}, {("U1 pin 1", "U1 pin 2")})

    def test_without_a_ground_it_asks_for_one_and_takes_the_one_given(self):
        got = self.plan([self.U_VCC, self.J_VCC], [])
        self.assertFalse(got["ok"])
        self.assertIn("ground", got["reason"])
        got = self.plan([self.U_VCC], [], ground=dict(side="top", x=1, y=1, label="point 1.00, 1.00 (top)"))
        self.assertEqual({r["ref_label"] for r in got["rows"]}, {"point 1.00, 1.00 (top)"})

    def row(self, id_, pad, value, what="dc", black=U_GND):
        return dict(id=id_, what=what, side="top", x_mm=str(pad[2]), y_mm=str(pad[3]), label="%s pin %s" % pad[:2], value=value,
                    ref_side="top", ref_x_mm=str(black[2]), ref_y_mm=str(black[3]), ref_label="%s pin %s" % black[:2])

    def test_one_trace_has_one_voltage(self):
        g = self.model([self.U_VCC, self.J_VCC, self.U_GND], [[(3, 3), (9, 3)]])
        said = self.M.conflicts(g, [self.row("V1", self.U_VCC, "3.31"), self.row("V2", self.J_VCC, "0.02")])
        self.assertEqual(len(said), 1)
        self.assertIn("U1 pin 1 (3.31 V)", said[0]["text"])
        self.assertIn("J1 pin 1 (0.02 V)", said[0]["text"])
        self.assertEqual((said[0]["side"], said[0]["x"]), ("top", 9))
        for a, b in (("3.31", "3.29"), ("3.31", ""), ("3.31", "OL")):
            self.assertEqual(self.M.conflicts(g, [self.row("V1", self.U_VCC, a), self.row("V2", self.J_VCC, b)]), [], b)
        other = self.row("V2", self.J_VCC, "0.02", black=("TP9", "1", 15, 12))
        self.assertEqual(self.M.conflicts(g, [self.row("V1", self.U_VCC, "3.31"), other]), [], "measured against something else")
        nowhere = [dict(self.row(i, p, v), ref_side="", ref_x_mm="", ref_y_mm="", ref_label="") for i, p, v in (("V1", self.U_VCC, "3.31"), ("V2", self.J_VCC, "0.02"))]
        self.assertEqual(len(self.M.conflicts(g, nowhere)), 1, "no black lead written down: taken for the same ground")
        ohms = [self.row("V1", self.U_VCC, "3", "ohm"), self.row("V2", self.J_VCC, "900", "ohm")]
        self.assertEqual(self.M.conflicts(g, ohms), [])

    def test_another_pad_of_the_same_ground_is_the_same_ground(self):
        g = self.model([self.U_VCC, self.J_VCC, self.U_GND, self.J_GND], self.TOP)
        rows = [self.row("V1", self.U_VCC, "3.31"), self.row("V2", self.J_VCC, "0.02", black=self.J_GND)]
        self.assertEqual(len(self.M.conflicts(g, rows)), 1)


if __name__ == "__main__":
    unittest.main()
