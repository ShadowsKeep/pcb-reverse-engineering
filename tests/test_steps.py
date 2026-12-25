"""run_steps.py: which steps are left, in which order, and what it says when one cannot be done."""

import contextlib
import io
import os
import unittest

from base import Project


class Steps(Project):
    PHOTOS = ("photos/whole-top.jpg", "photos/whole-bottom.png", "photos/IMG_1.jpg", "photos/IMG_2.jpg", "photos/IMG_3.jpg")

    def setUp(self):
        super().setUp()
        self.ran = []

    def go(self, *args, fail=None):
        """Run it with scripts that only write down that they were asked for. Returns (exit code or None, what was said)."""
        tool = self.load("run_steps")

        def script(name, args):
            self.ran.append(" ".join((name,) + tuple(args)))
            return 3 if name == fail else 0
        tool.run_script = script
        tool.kicad_python = lambda: self.kicad
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            try:
                code = tool.main(list(args))
            except SystemExit as e:
                code = e.code
        return code, said.getvalue() + (code if isinstance(code, str) else "")
    kicad = None

    def photos(self, names=PHOTOS):
        for n in names:
            self.write(n, b"x")

    def test_everything_in_order_from_the_photos(self):
        self.photos()
        code, said = self.go("--jobs", "2")
        self.assertFalse(code, said)
        self.assertEqual(self.ran, ["rectify_photo.py photos/whole-top.jpg --side top", "rectify_photo.py photos/whole-bottom.png --side bottom",
                                    "trace_outline.py", "match_photos.py --jobs 2", "build_grid_map.py --jobs 2", "find_features.py --detect",
                                    "map_traces.py"])
        self.assertIn("review_tool.py", said)

    def test_what_is_done_is_not_done_again(self):
        self.photos()
        for n in ("work/flat-top.jpg", "work/flat-bottom.jpg", "data/outline.csv", "work/registration.pkl", "maps/top-grid.jpg", "maps/bottom-grid.jpg"):
            self.write(n, b"x")
        self.go()
        self.assertEqual([r.split()[0] for r in self.ran], ["find_features.py", "map_traces.py"])

    def test_the_sharper_second_round(self):
        self.photos()
        self.go("--second-round")
        self.assertEqual([r.split(" --jobs")[0] for r in self.ran[3:7]], ["match_photos.py", "build_grid_map.py",
                         "match_photos.py --base grid --retry-unmatched --no-stitch", "build_grid_map.py --base grid"])

    def test_the_kicad_board_comes_before_the_traces_once_chips_are_named(self):
        self.photos()
        self.write("data/placement.csv", "ref,footprint,x_mm,y_mm,side,orient,value\nU1,a:b,1,1,top,,\n")
        self.kicad = "kicad-python"
        self.go()
        self.assertEqual(self.ran[-2:], ["export_kicad.py", "map_traces.py"])

    def test_named_chips_without_kicad(self):
        self.photos()
        self.write("data/placement.csv", "ref,footprint,x_mm,y_mm,side,orient,value\nU1,a:b,1,1,top,,\n")
        code, said = self.go()
        self.assertNotIn("export_kicad.py", self.ran)
        self.assertIn("KiCad", said)

    def test_the_photos_of_a_whole_side_can_have_any_name(self):
        self.photos(self.PHOTOS[2:])
        code, said = self.go()
        self.assertEqual(self.ran, [])
        self.assertTrue(code)
        self.assertIn("--top", said)
        self.go("--top", "photos/IMG_1.jpg", "--bottom", self.path("photos", "IMG_2.jpg"))
        self.assertIn("rectify_photo.py photos/IMG_1.jpg --side top", self.ran)
        self.assertIn("rectify_photo.py photos/IMG_2.jpg --side bottom", self.ran)

    def test_a_photo_that_is_not_there(self):
        self.photos()
        code, said = self.go("--top", "photos/other.jpg")
        self.assertTrue(code)
        self.assertIn("other.jpg", said)
        self.assertEqual(self.ran, [])

    def test_it_stops_at_the_step_that_fails(self):
        self.photos()
        code, said = self.go(fail="match_photos.py")
        self.assertTrue(code)
        self.assertEqual(self.ran[-1].split()[0], "match_photos.py")
        self.assertIn("match_photos.py", said)

    def test_the_editor_shows_the_same_steps(self):
        self.photos()
        shown = self.load("review_tool").state()["steps"]
        self.assertEqual([s["done"] for s in shown], [True] + [False] * (len(shown) - 1))
        self.assertTrue(all(os.path.exists(s["command"].split('"')[1]) for s in shown if s["command"]))


if __name__ == "__main__":
    unittest.main()
