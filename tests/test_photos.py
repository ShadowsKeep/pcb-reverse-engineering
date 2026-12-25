"""Matching the close-ups and building the block maps: the parts that need no photo."""

import os
import unittest

import numpy as np

from base import Project, run


class Photos(Project):
    def test_photos_that_cannot_be_read_are_named(self):
        for f in ("a.jpg", "b.HEIC", "c.tif", "notes.txt"):
            self.write("photos/" + f, "x")
        b = self.load("board")
        self.assertEqual([os.path.basename(p) for p in b.photo_files()], ["a.jpg"])
        self.assertEqual(b.photos_left_out(), ["b.HEIC", "c.tif"])

    def test_the_matcher_says_so(self):
        self.write("photos/IMG_1.heic", "x")
        code, text = run("match_photos.py", project=self.folder)
        self.assertIn("IMG_1.heic", text)
        self.assertIn("JPG", text)
        self.assertNotIn("Traceback", text)


class Matches(Project):
    def test_matching_some_photos_again_keeps_the_others(self):
        m = self.load("match_photos")
        old = [dict(name="a", side="top", inliers=40), dict(name="b", side="top", inliers=30), dict(name="c", side=None)]
        new = [dict(name="b", side="bottom", inliers=50)]
        got = {g["name"]: g for g in m.combine(old, new)}
        self.assertEqual(sorted(got), ["a", "b", "c"])
        self.assertEqual(got["b"]["side"], "bottom")

    def test_a_photo_that_no_longer_matches_does_not_wipe_a_good_match(self):
        m = self.load("match_photos")
        got = m.combine([dict(name="a", side="top", inliers=40)], [dict(name="a", side=None, why="no reliable match")])
        self.assertEqual(got[0]["side"], "top")

    def test_photos_that_were_deleted_are_dropped(self):
        m = self.load("match_photos")
        got = m.combine([dict(name="a", side="top"), dict(name="gone", side="top")], [], there={"a"})
        self.assertEqual([g["name"] for g in got], ["a"])


class Blocks(Project):
    CONFIG = {"name": "b", "width_mm": 41.0, "height_mm": 30.4}

    def test_a_narrow_last_block_has_a_sharpness(self):
        g = self.load("build_grid_map")
        noise = np.random.default_rng(1).normal(120, 20, (640, 64))
        self.assertTrue(np.isfinite(g.detail(noise)))
        self.assertGreater(g.detail(noise), g.detail(np.full((640, 64), 120.0)))
        self.assertTrue(np.isfinite(g.detail(noise[:20, :12])))

    def test_single_blocks_are_read_and_checked(self):
        g = self.load("build_grid_map")
        self.assertEqual(g.blocks("bottom:2:0, top:4:3"), [("bottom", 2, 0), ("top", 4, 3)])
        for bad in ("bottom", "left:0:0", "top:x:0", "top:5:0", "top:0:-1"):
            with self.subTest(bad), self.assertRaises(SystemExit) as stop:
                g.blocks(bad)
            self.assertIn(bad, str(stop.exception))

    def test_no_more_jobs_than_the_computer_has(self):
        self.assertLessEqual(self.load("board").JOBS, os.cpu_count() or 1)


class Parts(Project):
    def test_a_part_name_becomes_a_safe_file_name(self):
        c = self.load("crop_parts")
        self.assertEqual(c.file_name("U3"), "U3")
        for name in ("LED/driver", "..\\x", "a:b*?", "CON 1"):
            got = c.file_name(name)
            self.assertRegex(got, r"^[A-Za-z0-9._-]+$")
            self.assertFalse(got.startswith("."))
        self.assertNotEqual(c.file_name("a/b"), c.file_name("a:b"), "two parts never share a picture")


if __name__ == "__main__":
    unittest.main()
