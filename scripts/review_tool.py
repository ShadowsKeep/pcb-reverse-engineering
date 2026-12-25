"""Point-and-click editor for the board's vias, test pads, solder pads and parts.

Run from your project folder, then use the page that opens in your browser:
  python review_tool.py

It shows the map of each side with everything the detector found. You can add items it
missed, remove wrong ones, change what an item is, and click a piece of copper to see
what it joins. Every change is saved straight away to data/review.csv (a backup,
review.csv.bak, is kept), and the final lists (vias.csv, testpads.csv, pads.csv,
components.csv) are written again.

"Record a reading" stores multimeter readings in data/probes.csv: click two points (a
chip pin, via, pad or any spot), then say whether the meter beeped. Readings win over the
picture: a trace that beeped is joined, one that did not is cut. "Plan readings" lists which
pins of one part to check against another first. export_kicad.py turns connected readings
into nets, so KiCad draws them as ratsnest lines.

"Measure" is for volts, ohms, amps and signals: it makes a list of the places worth measuring,
shows on the photo where each lead goes, and keeps what you write down in
data/measurements.csv (measure.py says what is in it).

If review.csv is changed by something else while the page is open, the editor notices,
reloads the list and asks you to redo your last change, so nothing is overwritten.

Before there is anything to review, the page shows the steps that come first, which of them
are done, and the command for the next one.

It listens on this computer only. The page itself is in the editor/ folder: plain HTML, CSS
and JavaScript. Needs Pillow and numpy, as every step does.
"""

import argparse
import glob
import json
import math
import os
import re
import shutil
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board as BD  # noqa: E402
import measure  # noqa: E402
import run_steps  # noqa: E402

PORT = 8765
PAGE = os.path.join(HERE, "editor")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8"}
# the page loads its own files, pictures from here and the traces drawn as data addresses; nothing else, from nowhere else
RULE = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
MOST = 20_000_000              # bytes in one save

SIDES = ("top", "bottom")
KINDS = ("via", "testpad", "smallpad", "pad", "part")
FIELDS = ["action", "side", "kind", "id", "x_mm", "y_mm", "w_mm", "h_mm", "note"]
PROBE_FIELDS = ["id", "a_side", "a_x_mm", "a_y_mm", "a_label", "b_side", "b_x_mm", "b_y_mm", "b_label",
                "result", "ohms", "note", "time"]
FILES = {"review": ("review.csv", FIELDS), "probes": ("probes.csv", PROBE_FIELDS), "measurements": ("measurements.csv", measure.FIELDS)}
NAME = r"[A-Za-z0-9_.+-]{1,20}"        # of a part or pad, as printed on the board
SAVE = threading.Lock()        # one save at a time, and no reading halfway one
LISTS = threading.Lock()       # one writer of the final lists


class Refused(Exception):
    """A save that cannot be right. The text says why."""


# ------------------------------------------------------------------ what is saved

def _number(row, key, n, low, high, empty=False):
    text = row[key].strip()
    if not text and empty:
        return
    try:
        v = float(text)
    except ValueError:
        v = math.nan
    if not low <= v <= high:
        raise Refused("Row %d: %s should be a number from %g to %g, not %r." % (n, key, low, high, text[:40]))


def _choice(row, key, n, allowed):
    if row[key] not in allowed:
        raise Refused("Row %d: %s should be one of %s, not %r." % (n, key, ", ".join(allowed), row[key][:40]))


def _texts(row, fields, n):
    """The row with every field there, as text."""
    out = {}
    for k in fields:
        v = row.get(k)
        if v is None:
            v = ""
        if not isinstance(v, str) or len(v) > 500:
            raise Refused("Row %d: %s should be a short text." % (n, k))
        out[k] = v
    return out


def check_review(rows):
    out, seen = [], set()
    for n, r in enumerate(rows, 1):
        r = _texts(r, FIELDS, n)
        out.append(r)
        if not r["action"].strip() or r["action"].startswith("#"):
            continue                              # a remark somebody wrote in the file
        _choice(r, "action", n, ("add", "remove", "retype", "name"))
        if r["id"] and not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", r["id"]):
            raise Refused("Row %d: id may hold only letters, digits, dots and dashes, not %r." % (n, r["id"][:40]))
        if r["action"] == "add":
            _choice(r, "side", n, SIDES)
            _number(r, "x_mm", n, -BD.MARGIN, BD.BW + BD.MARGIN)
            _number(r, "y_mm", n, -BD.MARGIN, BD.BH + BD.MARGIN)
            if r["id"] and r["id"] in seen:
                raise Refused("Row %d: the id %s is used twice." % (n, r["id"]))
            seen.add(r["id"])
        elif not r["id"]:
            raise Refused("Row %d: id is missing: which item is meant?" % n)
        if r["action"] == "name" and not re.fullmatch(NAME, r["note"]):
            raise Refused("Row %d: a name is 1 to 20 letters, digits, dots and dashes, not %r." % (n, r["note"][:40]))
        if r["action"] in ("add", "retype"):
            _choice(r, "kind", n, KINDS)
            for k in ("w_mm", "h_mm"):
                _number(r, k, n, 0.01, max(BD.BW, BD.BH), empty=True)
    return out


def check_probes(rows):
    out = []
    for n, r in enumerate(rows, 1):
        r = _texts(r, PROBE_FIELDS, n)
        _choice(r, "result", n, ("connected", "open", "note"))
        for end in "ab":
            _choice(r, end + "_side", n, SIDES)
            _number(r, end + "_x_mm", n, -BD.MARGIN, BD.BW + BD.MARGIN)
            _number(r, end + "_y_mm", n, -BD.MARGIN, BD.BH + BD.MARGIN)
        _number(r, "ohms", n, 0, 1e12, empty=True)
        out.append(r)
    return out


def check_measurements(rows):
    out = []
    for n, r in enumerate(rows, 1):
        r = _texts(r, measure.FIELDS, n)
        _choice(r, "what", n, measure.WHAT)
        _choice(r, "side", n, SIDES)
        _choice(r, "ref_side", n, SIDES + ("",))
        for k, most in (("x_mm", BD.BW), ("y_mm", BD.BH)):
            _number(r, k, n, -BD.MARGIN, most + BD.MARGIN)
            _number(r, "ref_" + k, n, -BD.MARGIN, most + BD.MARGIN, empty=not r["ref_side"])
        if r["value"] != "OL":
            _number(r, "value", n, -1e12, 1e12, empty=True)
        _number(dict(expected=re.sub(r"^[<>]\s*(?=\S)", "", r["expected"])), "expected", n, -1e12, 1e12, empty=True)
        out.append(r)
    return out


CHECKS = {"review": check_review, "probes": check_probes, "measurements": check_measurements}


def version(what):
    path = os.path.join(BD.DATA, FILES[what][0])
    if not os.path.exists(path):
        return "0"
    st = os.stat(path)
    return "%d-%d" % (st.st_mtime_ns, st.st_size)


def save(what, rows, base):
    """Returns (saved, the version now). Refuses when the file changed since the page read it."""
    rows = CHECKS[what](rows)
    name, fields = FILES[what]
    path = os.path.join(BD.DATA, name)
    with SAVE:
        if base != version(what):
            return False, version(what)
        if os.path.exists(path):
            shutil.copyfile(path, path + ".bak")
        BD.write_rows(name, fields, [[r[k] for k in fields] for r in rows])
        return True, version(what)


def features():
    import find_features
    return find_features


def write_lists():
    """The final lists after a correction. Returns (what is in them, what went wrong)."""
    said = []
    try:
        with LISTS:
            F = features()
            if not os.path.exists(os.path.join(BD.DATA, "features-auto.csv")):
                return said, ""
            final = F.apply_review(F.load_auto(), say=said.append)
            return said + F.write_lists(final), ""
    except Exception as e:                        # the correction itself is saved: say what is wrong with the rest
        traceback.print_exc()
        return said, "Your change is saved, but the final lists could not be written: %s" % e


# ------------------------------------------------------------------ what the page shows

def names():
    """{id of an item: its name in the final lists}: tc1 is X1 there, or the name given by hand."""
    return {r["source_id"]: r["id"] for n in ("testpads.csv", "pads.csv", "components.csv") for r in BD.rows(n) if r.get("source_id")}


def state():
    with SAVE:
        saved = {k: BD.rows(FILES[k][0]) for k in FILES}
        now = {k: version(k) for k in FILES}
    # a remark or an empty cell comes out of the file as None: the page wants text
    saved = {k: [{f: r.get(f) or "" for f in FILES[k][1]} for r in v] for k, v in saved.items()}
    return dict(board=dict(name=BD.NAME, width=BD.BW, height=BD.BH, margin=BD.MARGIN, map_width=BD.MAP_W_MM, step=BD.STEP),
                auto=BD.rows("features-auto.csv"), review=saved["review"], version=now["review"],
                known=BD.rows("known-parts.csv"), boxes=BD.rows("placeholders.csv"), pins=BD.rows("known-pads.csv"),
                probes=saved["probes"], probe_version=now["probes"], measurements=saved["measurements"],
                measurement_version=now["measurements"], left_out=BD.photos_left_out(),
                maps={s: map_file(s) is not None for s in SIDES}, copper={s: copper_file(s) is not None for s in SIDES},
                names=names(), steps=run_steps.steps())


def map_file(side):
    for name in ("%s-grid.jpg", "%s-detail.jpg"):
        path = os.path.join(BD.MAPS, name % side)
        if os.path.exists(path):
            return path
    return None


def copper_file(side):
    path = os.path.join(BD.MAPS, "%s-copper.jpg" % side)
    return path if os.path.exists(path) else None


class Tracer:
    """What is joined to what. Worked out when first asked for (about 15 seconds) and again after a change."""
    FROM = ("features-auto.csv", "review.csv", "probes.csv", "known-pads.csv", "known-parts.csv", "outline.csv")

    def __init__(self):
        self.lock = threading.Lock()
        self.graph, self.made_of = None, None

    def now(self):
        files = [os.path.join(BD.DATA, n) for n in self.FROM] + [p for p in map(map_file, SIDES) if p]
        return [(f, os.stat(f).st_mtime_ns) for f in files if os.path.exists(f)]

    def get(self):
        import trace_graph
        with self.lock:
            made_of = self.now()
            if self.graph is None or made_of != self.made_of:
                self.graph = trace_graph.build()
                self.made_of = made_of
            return trace_graph, self.graph


TRACER = Tracer()


def places(q):
    """Where to measure. q: the ground point given by hand, if there is one."""
    _, g = TRACER.get()
    functions = {(p["ref"], p["pad"]): p.get("function") or "" for p in BD.rows("known-pads.csv")}
    ground = dict(side=q["side"], x=float(q["x"]), y=float(q["y"]), label=q["label"]) if q.get("label") else None
    return measure.plan(g, functions, ground)


def problems():
    """Everything worth a second look, from the traces and the readings."""
    G, g = TRACER.get()
    out = []

    def add(kind, text, side="", x=None, y=None):
        out.append(dict(kind=kind, text=text, side=side, x=x, y=y))
    for side in SIDES:
        if g.clear[side] < G.PLAIN:
            add("error", "Copper and bare board are hard to tell apart on the %s side: the light is uneven or the photos are "
                "not sharp. Expect missing and wrong connections, and photograph it again if you can." % side, side)
    check = G.self_check(g)
    if check:
        for a, b in check["mixed"]:
            add("error", "%s and %s are joined, and should not be. Measure along the traces to find where." % (a, b))
        for net, (most, of) in sorted(check["split"].items()):
            if most < of:
                add("warning", "%s should be one net, but only %d of its %d pads are together." % (net, most, of))
    else:
        add("info", "Name two nets you are sure of (such as VCC and GND) in data/netmap.csv and export to KiCad. "
            "The net list can then check itself.")
    rows = {p["id"]: p for p in BD.rows("probes.csv")}
    compared = G.check_probes(g, list(rows.values()))
    for r in compared["readings"]:
        p = rows.get(r["id"])
        if p and r["status"] != "agrees":
            known = r["id"] in g.before and r["id"] not in g.unsolved
            add("info" if known else "warning", "%s to %s: %s." % (r["a"], r["b"], r["status"]), p["a_side"],
                float(p["a_x_mm"]), float(p["a_y_mm"]))
    for d in measure.conflicts(g, BD.rows("measurements.csv")):
        add("warning", d["text"], d["side"], d["x"], d["y"])
    for d in G.doubts(g):
        add("info", d["text"], d["side"], d["x"], d["y"])
    for e in g.loose:
        add("info", "A trace ends here and nothing was found: a missed via, or a stretch hidden by print?", e["side"], e["x"], e["y"])
    return dict(ok=True, problems=out, verdict=check["verdict"] if check else None,
                readings={k: compared[k] for k in ("agree", "disagree", "unknown")})


# ------------------------------------------------------------------ the server

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "board-editor", ""

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="text/plain; charset=utf-8"):
        if not isinstance(body, (bytes, str)):
            body, ctype = json.dumps(body), "application/json"
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                     ("Content-Security-Policy", RULE), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("Cross-Origin-Resource-Policy", "same-origin")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def file(self, path, missing):
        if not path or not os.path.isfile(path):
            return self.send(404, missing)
        with open(path, "rb") as fh:
            self.send(200, fh.read(), TYPES.get(os.path.splitext(path)[1], "image/jpeg"))

    def welcome(self):
        """Only pages this server sent itself. A name that points here (a site can make one) is not enough."""
        port = self.server.server_address[1]
        names = {"%s:%d" % (n, port) for n in ("localhost", "127.0.0.1")}
        origin = self.headers.get("Origin")
        if self.headers.get("Host", "").lower() in names and (origin is None or origin.lower() in {"http://" + n for n in names}):
            return True
        self.close_connection = True              # what was sent along is not read
        self.send(403, "forbidden")
        return False

    def do_GET(self):
        if not self.welcome():
            return
        path, _, query = self.path.partition("?")
        q = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
        if path == "/":
            self.file(os.path.join(PAGE, "index.html"), "the editor folder is missing")
        elif path.startswith("/editor/"):
            name = path[8:]
            self.file(os.path.join(PAGE, name) if name in os.listdir(PAGE) else None, "not found")
        elif re.fullmatch(r"/(map|copper)/(top|bottom)\.jpg", path):
            _, kind, side = path[:-4].split("/")
            self.file((map_file if kind == "map" else copper_file)(side), "not made yet")
        elif path == "/api/state":
            self.answer(state)
        elif path == "/api/problems":
            self.answer(problems)
        elif path == "/api/measure":
            self.answer(lambda: places(q))
        elif path == "/api/trace":
            self.answer(lambda: (lambda G, g: G.trace(g, q["side"], float(q["x"]), float(q["y"]), q.get("vias") != "0"))(*TRACER.get()))
        elif path == "/api/plan":
            self.answer(lambda: (lambda G, g: G.probe_plan(g, BD.rows("known-pads.csv"), q["from"], q["to"]))(*TRACER.get()))
        else:
            self.send(404, "not found")

    def answer(self, work):
        """Send what `work` returns, or say what went wrong: the page stays alive."""
        try:
            out = work()
        except Exception as e:
            traceback.print_exc()
            out = dict(ok=False, reason="That did not work: %s" % (e or type(e).__name__))
        self.send(200, out)

    def do_POST(self):
        if not self.welcome():
            return
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > MOST:
            self.close_connection = True
            return self.send(413, "too much, or no size given")
        raw = self.rfile.read(int(size))
        what = self.path[5:] if self.path.startswith("/api/") else ""
        if what not in FILES:
            return self.send(404, "not found")
        if self.headers.get_content_type() != "application/json":
            return self.send(415, "send application/json")
        try:
            body = json.loads(raw)
            if not (isinstance(body, dict) and isinstance(body.get("rows"), list) and all(isinstance(r, dict) for r in body["rows"])):
                raise Refused("The page sent something that is not a list. Reload it.")
            done, now = save(what, body["rows"], str(body.get("base")))
        except (Refused, ValueError) as e:
            return self.send(400, dict(ok=False, reason=str(e)))
        except OSError as e:
            return self.send(500, dict(ok=False, reason="The file could not be written: %s" % e))
        if not done:
            return self.send(409, dict(ok=False, version=now, reason="The file was changed by something else."))
        said, problem = write_lists() if what == "review" else ([], "")
        self.send(200, dict(ok=True, version=now, lists=said, names=names(), problem=problem))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"         # on Windows this would let two editors share one port

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):       # the page was closed halfway: no news
            super().handle_error(request, client_address)


def serve(port):
    return Server(("127.0.0.1", port), Handler)


def serve_near(port, tries=20):
    """The first free port from this one on: the editor may be open for another board."""
    for p in range(port, min(65536, port + tries)):
        try:
            return serve(p)
        except OSError:
            continue
    sys.exit("No free port from %d to %d. Give one with --port." % (port, port + tries - 1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, help="the port to use (default: %d, or the next free one)" % PORT)
    ap.add_argument("--no-browser", action="store_true", help="do not open the page")
    a = ap.parse_args()
    if a.port is None:
        srv = serve_near(PORT)
    else:
        try:
            srv = serve(a.port)
        except (OSError, OverflowError):
            sys.exit("Port %d is in use, or not allowed. Leave --port out to take the next free one." % a.port)
    url = "http://localhost:%d/" % srv.server_address[1]
    print("The editor is at %s   (Ctrl+C to stop)" % url, flush=True)
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
