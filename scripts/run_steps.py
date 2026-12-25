"""Run every step that is not done yet, from the photos to the lists you check in the editor.

Usage (from your project folder):
  python run_steps.py                              if the photos of a whole side are named whole-top and whole-bottom
  python run_steps.py --top photos/IMG_1.jpg --bottom photos/IMG_2.jpg         if they have other names

--second-round   place the close-ups again on the first map: more of them fit, and the map gets sharper. Takes about
                 twice as long. Worth it for a real board
--jobs           photos worked on at once. Fewer need less memory

A step is done when its result is there: delete the result to do the step again. After new photos, run
match_photos.py and build_grid_map.py yourself. Your corrections (data/review.csv) and readings are never touched.

The steps, in order: rectify_photo.py for each side, trace_outline.py, match_photos.py, build_grid_map.py,
find_features.py --detect, export_kicad.py (if you have named chips in data/placement.csv), map_traces.py.
"""

import argparse
import glob
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as BD  # noqa: E402
from find_kicad import kicad_python  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def there(*names):
    """Are all of these in the project folder?"""
    return all(glob.glob(os.path.join(glob.escape(BD.PROJECT), n)) for n in names)


def command(script, more=""):
    return 'python "%s"%s' % (os.path.join(HERE, script), " " + more if more else "")


def steps():
    """The road from the photos to the KiCad file: what is done, and the command for each step."""
    out = [
        ("Take the photos", "One of each whole side, and many close-ups. Put them in the photos folder.", "", bool(BD.photo_files())),
        ("Flatten the two photos of a whole side", "Once for each side.",
         command("rectify_photo.py", "photos/whole-top.jpg --side top"), there("work/flat-top.jpg", "work/flat-bottom.jpg")),
        ("Trace the outline and the holes", "", command("trace_outline.py"), there("data/outline.csv")),
        ("Place every close-up", "Takes a few minutes.", command("match_photos.py"), there("work/registration.pkl")),
        ("Build the maps", "", command("build_grid_map.py"), there("maps/top-grid.jpg", "maps/bottom-grid.jpg")),
        ("Find vias, pads and parts", "", command("find_features.py", "--detect"), there("data/features-auto.csv")),
        ("Correct the lists", "In this editor.", "", there("data/review.csv")),
        ("Write the KiCad board", "Needs KiCad 8 or newer. Name your chips in data/placement.csv first.",
         command("export_kicad.py"), there("kicad/*.kicad_pcb")),
        ("Follow the copper", "Writes the net list and the copper pictures.", command("map_traces.py"), there("data/nets-auto.csv")),
    ]
    return [dict(title=t, detail=d, command=c, done=bool(x)) for t, d, c, x in out]


def whole(side, given):
    """The photo of one whole side, as the scripts want to be told: photos/<name>."""
    if given:
        for path in (given, os.path.join(BD.PROJECT, given), os.path.join(BD.PHOTOS, given)):
            if os.path.isfile(path):
                path = os.path.abspath(path)
                inside = os.path.normcase(path).startswith(os.path.normcase(BD.PROJECT) + os.sep)
                return os.path.relpath(path, BD.PROJECT).replace(os.sep, "/") if inside else path
        sys.exit("There is no photo %s" % given)
    for path in BD.photo_files():
        if BD.photo_name(path).lower() == "whole-" + side:
            return "photos/" + os.path.basename(path)
    sys.exit("Which photo shows the whole %s side? Name it whole-%s.jpg, or say it with --%s photos/<name>.jpg" % (side, side, side))


def left_to_do(a):
    """[(script, its arguments)] for every step without a result."""
    out, jobs = [], ("--jobs", str(a.jobs))
    for side in ("top", "bottom"):
        if not os.path.exists(BD.flat(side)):
            out.append(("rectify_photo.py", (whole(side, getattr(a, side)), "--side", side)))
    if not there("data/outline.csv"):
        out.append(("trace_outline.py", ()))
    if not there("work/registration.pkl"):
        out.append(("match_photos.py", jobs))
    if not there("maps/top-grid.jpg", "maps/bottom-grid.jpg"):
        out.append(("build_grid_map.py", jobs))
        if a.second_round:
            out.append(("match_photos.py", ("--base", "grid", "--retry-unmatched", "--no-stitch") + jobs))
            out.append(("build_grid_map.py", ("--base", "grid") + jobs))
    if not there("data/features-auto.csv"):
        out.append(("find_features.py", ("--detect",)))
    if there("data/placement.csv") and not there("kicad/*.kicad_pcb") and kicad_python():
        out.append(("export_kicad.py", ()))       # before the traces: they end at the pins it writes down
    if not there("data/nets-auto.csv"):
        out.append(("map_traces.py", ()))
    return out


def run_script(name, args):
    return subprocess.run([sys.executable, os.path.join(HERE, name)] + list(args), cwd=BD.PROJECT,
                          env=dict(os.environ, PCB_PROJECT=BD.PROJECT)).returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--top", help="the photo of the whole top side")
    ap.add_argument("--bottom", help="the photo of the whole bottom side")
    ap.add_argument("--second-round", action="store_true", help="place the close-ups again on the first map")
    ap.add_argument("--jobs", type=int, default=BD.JOBS, help="photos worked on at once (default %d)" % BD.JOBS)
    a = ap.parse_args(argv)
    if not BD.photo_files():
        sys.exit("There are no photos in %s" % BD.PHOTOS)
    todo = left_to_do(a)
    for n, (script, args) in enumerate(todo, 1):
        print("\n[%d of %d] %s" % (n, len(todo), " ".join((script,) + tuple(args))), flush=True)
        began = time.time()
        if run_script(script, args):
            sys.exit("\n%s did not finish: see above. When that is solved, run this again: it goes on from here." % script)
        print("done in %.0f s" % (time.time() - began), flush=True)
    print("\n%s Check what was found, in your browser:\n  %s" % ("Every step is done." if todo else "Nothing is left to do.", command("review_tool.py")))
    if there("data/placement.csv") and not there("kicad/*.kicad_pcb"):
        print("No KiCad board was written: KiCad 8 or newer was not found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
