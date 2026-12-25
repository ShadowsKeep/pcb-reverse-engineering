"""The project file, the lists in data/, and what a script says when something is missing."""

import os
import unittest

from base import SCRIPTS, Project, run

STEPS = [f for f in sorted(os.listdir(SCRIPTS)) if f.endswith(".py") and "def main(" in open(os.path.join(SCRIPTS, f), encoding="utf-8").read()]


class BoardFile(Project):
    def says(self, content):
        self.write("board.json", content)
        code, text = run("trace_outline.py", project=self.folder)
        self.assertNotIn("Traceback", text)
        self.assertNotEqual(code, 0)
        self.assertIn("board.json", text)
        return text

    def test_a_file_saved_by_notepad_with_a_byte_order_mark_is_read(self):
        self.write("board.json", b"\xef\xbb\xbf" + b'{"name": "b", "width_mm": 20, "height_mm": 15}')
        self.assertEqual(self.load("board").BW, 20.0)

    def test_a_missing_comma_is_explained_with_its_line(self):
        self.assertIn("line 2", self.says('{"name": "b"\n "width_mm": 20, "height_mm": 15}'))

    def test_a_missing_size_is_named(self):
        self.assertIn("height_mm", self.says('{"name": "b", "width_mm": 20}'))

    def test_a_size_that_is_no_number_or_not_above_zero_is_named(self):
        self.assertIn("width_mm", self.says('{"width_mm": "20 mm", "height_mm": 15}'))
        self.assertIn("height_mm", self.says('{"width_mm": 20, "height_mm": 0}'))


class Lists(Project):
    def test_a_list_saved_by_a_spreadsheet_is_read(self):
        self.write("data/a.csv", b"\xef\xbb\xbfnet,ref\r\nVDD,U1\r\n")
        self.write("data/b.csv", "name\nWiderstand für Ω\n".encode("cp1252", "replace"))
        b = self.load("board")
        self.assertEqual(b.rows("a.csv"), [{"net": "VDD", "ref": "U1"}])
        self.assertIn("für", b.rows("b.csv")[0]["name"])

    def test_a_list_that_is_not_there_is_empty(self):
        self.assertEqual(self.load("board").rows("none.csv"), [])

    def test_a_list_is_written_whole_or_not_at_all(self):
        b = self.load("board")
        b.write_rows("a.csv", ["x"], [[1]])

        def broken():
            yield [2]
            raise RuntimeError("stop halfway")
        with self.assertRaises(RuntimeError):
            b.write_rows("a.csv", ["x"], broken())
        self.assertEqual(self.read("data/a.csv"), "x\n1\n")


class EditedByHand(Project):
    """A file a script writes may have been changed by hand since. It is kept, not written over."""

    def test_a_file_changed_since_is_kept_under_another_name(self):
        b = self.load("board")
        path = self.write("kicad/x.kicad_pcb", "made by the script")
        b.remember(path)
        self.assertIsNone(b.keep_if_changed(path))
        self.write("kicad/x.kicad_pcb", "with my own traces")
        kept = b.keep_if_changed(path)
        self.assertEqual(self.read("kicad/" + os.path.basename(kept)), "with my own traces")
        self.write("kicad/x.kicad_pcb", "changed again")
        self.assertNotEqual(b.keep_if_changed(path), kept)

    def test_a_file_from_before_this_was_remembered_is_kept_too(self):
        path = self.write("kicad/x.kicad_pcb", "who knows")
        self.assertIsNotNone(self.load("board").keep_if_changed(path))

    def test_nothing_to_keep(self):
        self.assertIsNone(self.load("board").keep_if_changed(self.path("kicad", "none.kicad_pcb")))


class Help(unittest.TestCase):
    def test_every_script_explains_itself_outside_a_project(self):
        from concurrent.futures import ThreadPoolExecutor
        steps = [s for s in STEPS if s != "export_kicad.py"]       # that one runs in KiCad's own Python
        with ThreadPoolExecutor(4) as pool:
            for script, (code, text) in zip(steps, pool.map(lambda s: run(s, "--help"), steps)):
                with self.subTest(script):
                    self.assertEqual(code, 0, text)
                    self.assertIn("usage", text.lower())
                    self.assertGreater(len(text), 250, "the help says what the script is for")

    def test_outside_a_project_a_script_says_what_is_missing(self):
        code, text = run("trace_outline.py")
        self.assertNotEqual(code, 0)
        self.assertIn("board.json", text)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
