"""The KiCad export, run with KiCad's own Python. Left out on a computer without KiCad."""

import csv
import importlib
import importlib.util
import os
import subprocess
import unittest

from base import SCRIPTS, Project, run

PYTHON = importlib.import_module("find_kicad").kicad_python()


@unittest.skipUnless(PYTHON, "KiCad is not installed")
class Export(Project):
    def setUp(self):
        super().setUp()
        self.write("data/outline.csv", "x_mm,y_mm\n0,0\n20,0\n20,15\n0,15\n")
        self.write("data/holes.csv", "x_mm,y_mm,dia_mm,note\n")
        self.write("data/vias.csv", b"\xef\xbb\xbfid,x_mm,y_mm\r\nv1,12,12\r\n")          # saved by a spreadsheet
        self.write("data/placement.csv", "ref,footprint,x_mm,y_mm,side,orient,value\n"
                   'J1,Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical,4,5,top,"1:U,2:D",header\n'
                   "U1,Package_SO:SOIC-8_3.9x4.9mm_P1.27mm,12,6,bottom,1:TL,Prüfchip Ω\n")
        self.write("data/netmap.csv", "net,ref,pin\nVCC,U1,8\n")
        self.write("data/probes.csv", "id,a_side,a_x_mm,a_y_mm,a_label,b_side,b_x_mm,b_y_mm,b_label,result,ohms,note,time\n"
                   "p1,top,4,4,J1 pin 1,bottom,12,6,U1 pin 8,connected,,,\n")
        self.write("work/flat-top.jpg", b"")
        os.remove(self.path("work", "flat-top.jpg"))

    def export(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        r = subprocess.run([PYTHON, os.path.join(SCRIPTS, "export_kicad.py")] + list(args), cwd=self.folder,
                           env=dict(env, PCB_PROJECT=self.folder, PYTHONIOENCODING="utf-8"), capture_output=True, text=True,
                           encoding="utf-8", timeout=120)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def pads(self):
        with open(self.path("data", "known-pads.csv"), encoding="utf-8") as fh:
            return {(r["ref"], r["pad"]): r for r in csv.DictReader(fh)}

    def test_pins_that_go_through_the_board_count_for_both_sides(self):
        self.export()
        pads = self.pads()
        self.assertEqual(pads["J1", "1"]["side"], "both")
        self.assertEqual(pads["U1", "1"]["side"], "bottom")

    def test_known_and_measured_nets_and_values_reach_the_board(self):
        self.export()
        text = self.read("kicad/test-board.kicad_pcb")
        self.assertIn("Prüfchip Ω", text)
        self.assertEqual(self.pads()["J1", "1"]["net"], "VCC")
        self.assertEqual(text.count("(via"), 1)

    def test_a_small_part_has_its_name_and_a_pad_at_each_end(self):
        self.write("data/components.csv", "id,side,x_mm,y_mm,w_mm,h_mm,body,size_class,source_id,note,axis,middle_mm\n"
                   "R7,top,8,12,2.5,0.8,black,R/C0805,tc1,,x,1.0\nX2,bottom,16,12,0.8,2.5,black,R/C0805,bc1,,y,1.0\nX3,top,16,3,4,4,black,larger part,tc2,,,\n")
        self.export()
        text = self.read("kicad/test-board.kicad_pcb")
        for name, pads in (("R7", 2), ("X2", 2), ("X3", 0)):
            part = next(p for p in text.split("(footprint ")[1:] if '"Reference" "%s"' % name in p)
            self.assertEqual(part.count("(pad "), pads, name)
            self.assertIn('"%s.Cu"' % ("B" if name == "X2" else "F"), part[:300])

    def test_a_board_edited_in_kicad_is_not_overwritten(self):
        self.export()
        _, text = self.export()
        self.assertEqual(len(os.listdir(self.path("kicad"))), 1, "an unchanged board needs no copy")
        with open(self.path("kicad", "test-board.kicad_pcb"), "a", encoding="utf-8") as fh:
            fh.write("\n")
        _, text = self.export()
        kept = [f for f in os.listdir(self.path("kicad")) if "-edited-" in f]
        self.assertEqual(len(kept), 1)
        self.assertIn(kept[0], text)

    def test_it_explains_itself(self):
        code, text = self.export("--help")
        self.assertEqual(code, 0)
        self.assertIn("placement.csv", text)

    def test_the_box_of_a_part_is_its_body_and_pins_and_no_more(self):
        """A via close beside a chip must stay free to be found: the lines KiCad draws round a part do not count."""
        self.export()
        with open(self.path("data", "known-parts.csv"), newline="", encoding="utf-8") as fh:
            box = next({k: float(v) for k, v in r.items() if k.endswith("_mm")} for r in csv.DictReader(fh) if r["ref"] == "U1")
        short, long_ = sorted((box["x1_mm"] - box["x0_mm"], box["y1_mm"] - box["y0_mm"]))
        self.assertAlmostEqual(short, 4.9, delta=0.15)       # the body
        self.assertAlmostEqual(long_, 6.9, delta=0.15)       # from the outside of one row of pins to the other

    def test_any_python_will_do_it_finds_kicads_own(self):
        code, text = run("export_kicad.py", project=self.folder)
        self.assertEqual(code, 0, text)
        self.assertTrue(os.path.exists(self.path("kicad", "test-board.kicad_pcb")), text)

    def test_a_wrong_line_in_the_placement_list_is_named(self):
        self.write("data/placement.csv", "ref,footprint,x_mm,y_mm,side,orient,value\nU7,Package_SO:NoSuchThing,1,1,top,,\n")
        code, text = self.export()
        self.assertNotEqual(code, 0)
        self.assertIn("U7", text)


class NoKiCad(Project):
    def test_without_kicad_it_says_what_is_needed(self):
        if importlib.util.find_spec("pcbnew"):
            self.skipTest("this Python has KiCad's module")
        code, text = run("export_kicad.py", project=self.folder, env={"KICAD_PYTHON": self.path("nothing-here")})
        self.assertNotEqual(code, 0)
        self.assertIn("KiCad 8", text)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
