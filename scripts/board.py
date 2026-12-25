"""Project settings shared by every script.

A project is a folder with a board.json and a photos/ folder. Run the scripts from inside
that folder, or point the PCB_PROJECT environment variable at it.

board.json:
  {
    "name": "my board",
    "width_mm": 60.0,              board width, measured with calipers (left to right, top view)
    "height_mm": 40.0,             board height
    "closeup_px_per_mm": [34, 82]  optional: how close the close-up photos were taken
  }

Folders (made on demand):
  photos/   your photos, any file names (.jpg, .jpeg, .png)
  work/     intermediate files: flattened overview photos, photo matches, review pictures
  maps/     the stitched maps of each side
  data/     CSV lists: outline, holes, vias, test pads, pads, parts, and your corrections
"""

import csv
import glob
import hashlib
import io
import json
import math
import os
import sys

PROJECT = os.path.abspath(os.environ.get("PCB_PROJECT") or os.getcwd())
_CFG_FILE = os.path.join(PROJECT, "board.json")
_ASKED_HELP = any(a in ("-h", "--help") for a in sys.argv[1:])      # help works anywhere, also outside a project


def _config():
    """board.json, or a plain word about what is wrong with it."""
    if not os.path.exists(_CFG_FILE):
        if _ASKED_HELP:
            return {"width_mm": 10.0, "height_mm": 10.0}
        sys.exit("board.json not found in %s\nRun the scripts from your project folder, or set PCB_PROJECT. "
                 "See the README for the three lines board.json needs." % PROJECT)
    with open(_CFG_FILE, "rb") as fh:
        text = fh.read().decode("utf-8-sig", "replace")
    try:
        cfg = json.loads(text)
    except ValueError as e:
        sys.exit("board.json cannot be read: %s, line %d. Often a missing comma or quote on the line above.\n%s"
                 % (e.msg, e.lineno, _CFG_FILE))
    if not isinstance(cfg, dict):
        sys.exit("board.json must be one block in curly brackets: {\"name\": ..., \"width_mm\": ..., \"height_mm\": ...}")
    for key in ("width_mm", "height_mm"):
        v = cfg.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v < 2000:
            sys.exit("board.json needs %s: the size of the board in millimetres, a plain number such as 60.0 (found: %s)"
                     % (key, "nothing" if v is None else json.dumps(v)))
    px = cfg.get("closeup_px_per_mm", [34, 82])
    if not (isinstance(px, list) and len(px) == 2 and all(isinstance(v, (int, float)) and v > 0 for v in px) and px[0] < px[1]):
        sys.exit("board.json: closeup_px_per_mm must be two numbers, the smaller first, such as [34, 82]")
    return cfg


CFG = _config()
NAME = CFG.get("name", os.path.basename(PROJECT))
BW, BH = float(CFG["width_mm"]), float(CFG["height_mm"])
MARGIN = 2.0                 # mm of background kept round the board in every map
FLAT_PPMM = 30.0             # pixels per mm of the flattened overview photos
STEP = 10.0                  # the maps are built in blocks of this many mm
MAP_W_MM, MAP_H_MM = BW + 2 * MARGIN, BH + 2 * MARGIN
COLS, ROWS = int(math.ceil(BW / STEP - 1e-6)), int(math.ceil(BH / STEP - 1e-6))
CLOSEUP_PPMM = tuple(CFG.get("closeup_px_per_mm", (34.0, 82.0)))

PHOTOS = os.path.join(PROJECT, "photos")
WORK = os.path.join(PROJECT, "work")
MAPS = os.path.join(PROJECT, "maps")
DATA = os.path.join(PROJECT, "data")
if os.path.exists(_CFG_FILE):
    for _d in (WORK, MAPS, DATA):
        os.makedirs(_d, exist_ok=True)
JOBS = max(1, min(6, (os.cpu_count() or 2) - 1))      # how many photos are worked on at once, unless --jobs says otherwise

_EXT = (".jpg", ".jpeg", ".png")
_OTHER = (".heic", ".heif", ".tif", ".tiff", ".webp", ".bmp", ".dng", ".raw", ".avif", ".gif")      # pictures, but not read


def flat(side):
    """The flattened, to-scale overview photo of one side."""
    return os.path.join(WORK, "flat-%s.jpg" % side)


def photo_files():
    return sorted(f for f in glob.glob(os.path.join(PHOTOS, "*")) if f.lower().endswith(_EXT))


def photos_left_out():
    """Pictures in photos/ of a kind the scripts do not read."""
    return sorted(os.path.basename(f) for f in glob.glob(os.path.join(PHOTOS, "*")) if f.lower().endswith(_OTHER))


def tell_left_out():
    left = photos_left_out()
    if left:
        print("%d photo%s cannot be read, save %s as JPG or PNG: %s" % (
            len(left), "" if len(left) == 1 else "s", "it" if len(left) == 1 else "them",
            ", ".join(left[:8]) + (" and %d more" % (len(left) - 8) if len(left) > 8 else "")), flush=True)


def photo_name(path):
    return os.path.splitext(os.path.basename(path))[0]


def photo_path(name):
    for f in glob.glob(os.path.join(PHOTOS, glob.escape(name) + ".*")):
        if f.lower().endswith(_EXT):
            return f
    return os.path.join(PHOTOS, name + ".jpg")


def photo_file(name):
    return os.path.basename(photo_path(name))


def overview_photos():
    """Names of the photos the flattened overviews were made from: they are not close-ups."""
    names = set()
    for side in ("top", "bottom"):
        f = flat(side) + ".source.txt"
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                names.add(fh.read().strip())
    return names


def rows(name):
    """The rows of a list in data/, or none if the file is not there. Reads what a spreadsheet saves, too."""
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        return []
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:                 # saved by an older version, or by a program that does not use UTF-8
        text = raw.decode("cp1252", "replace")
    return list(csv.DictReader(io.StringIO(text, newline="")))


def write_rows(name, head, table):
    """Write a list to data/ in one go: a stop halfway leaves the old list whole."""
    path = os.path.join(DATA, name)
    with open(path + ".tmp", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(head)
        w.writerows(table)
    os.replace(path + ".tmp", path)


def _mark(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _marks():
    try:
        with open(os.path.join(WORK, "written.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def remember(path):
    """Note how a file looked when a script wrote it, so a later run can tell whether it was edited since."""
    marks = _marks()
    marks[os.path.relpath(path, PROJECT).replace(os.sep, "/")] = _mark(path)
    with open(os.path.join(WORK, "written.json"), "w", encoding="utf-8") as fh:
        json.dump(marks, fh, indent=1)


def keep_if_changed(path):
    """Before writing a file again: if it is not as a script left it, put it aside. Returns the kept file, or None."""
    if not os.path.exists(path) or _marks().get(os.path.relpath(path, PROJECT).replace(os.sep, "/")) == _mark(path):
        return None
    stem, ext = os.path.splitext(path)
    n = 1
    while os.path.exists("%s-edited-%d%s" % (stem, n, ext)):
        n += 1
    kept = "%s-edited-%d%s" % (stem, n, ext)
    os.replace(path, kept)
    return kept


def font(size):
    """A font for the pictures: whichever of these the computer has."""
    from PIL import ImageFont
    for face in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _friendly(exc_type, exc, tb):
    """A missing input file means an earlier step has not been run: say so plainly."""
    if issubclass(exc_type, FileNotFoundError) and getattr(exc, "filename", None):
        rel = os.path.relpath(exc.filename, PROJECT) if str(exc.filename).startswith(PROJECT) else exc.filename
        sys.exit("Missing file: %s\nAn earlier step makes it. The steps, in order, are in the README." % rel)
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = _friendly
