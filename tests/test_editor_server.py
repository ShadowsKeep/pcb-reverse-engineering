"""The editor's server: what it saves, what it refuses, and who may talk to it."""

import contextlib
import http.client
import io
import json
import os
import socket
import threading
import unittest

from base import SCRIPTS, Project, run

AUTO = "id,side,kind,x_mm,y_mm,w_mm,h_mm\ntv1,top,via,4,4,0.62,0.62\ntc1,top,part,9,7,1.6,0.8\nbv1,bottom,via,4,4,0.62,0.62\n"
ADD = dict(action="add", side="top", kind="via", id="ta1", x_mm="5.00", y_mm="6.00", w_mm="0.60", h_mm="0.60", note="")
PROBE = dict(id="M1", a_side="top", a_x_mm="4", a_y_mm="4", a_label="via tv1", b_side="top", b_x_mm="9", b_y_mm="7", b_label="U1 pin 2",
             result="connected", ohms="", note="", time="2026-01-02 10:00")


VOLTS = dict(id="V1", what="dc", side="top", x_mm="9", y_mm="7", label="U1 pin 2", ref_side="top", ref_x_mm="4", ref_y_mm="4",
             ref_label="via tv1", expected="3.3", value="3.29", note="the supply", time="2026-01-02 10:00")


class Server(Project):
    LISTS = True

    def setUp(self):
        super().setUp()
        if self.LISTS:
            self.write("data/features-auto.csv", AUTO)
        self.tool = self.load("review_tool")
        self.srv = self.tool.serve(0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def ask(self, method, path, body=None, host=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        self.addCleanup(c.close)
        raw = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        c.putrequest(method, path, skip_host=True)
        c.putheader("Host", host if host is not None else "localhost:%d" % self.port)
        head = {"Content-Type": "application/json"} if raw is not None else {}
        head.update({k.replace("_", "-"): v for k, v in headers.items()})
        if raw is not None:
            c.putheader("Content-Length", str(len(raw)))
        for k, v in head.items():
            c.putheader(k, v)
        c.endheaders(raw)
        r = c.getresponse()
        data = r.read()
        self.head = r.headers
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data

    def state(self):
        return self.ask("GET", "/api/state")[1]

    def save(self, *rows, **more):
        return self.ask("POST", "/api/review", dict(base=self.state()["version"], rows=list(rows)), **more)


class Who(Server):
    def test_only_this_computer_by_its_own_names(self):
        for host in ("localhost:%d" % self.port, "127.0.0.1:%d" % self.port):
            self.assertEqual(self.ask("GET", "/api/state", host=host)[0], 200, host)
        for host in ("evil.example", "localhost.evil.example:%d" % self.port, "localhost:1", "", "127.0.0.1.nip.io:%d" % self.port):
            self.assertEqual(self.ask("GET", "/api/state", host=host)[0], 403, host)

    def test_another_page_cannot_save(self):
        for origin in ("http://localhost.evil.example", "https://127.0.0.1.evil.example", "http://localhost:1", "null"):
            self.assertEqual(self.save(ADD, Origin=origin)[0], 403, origin)
        self.assertEqual(self.save(ADD, Origin="http://localhost:%d" % self.port)[0], 200)

    def test_a_plain_form_cannot_save(self):
        self.assertEqual(self.save(ADD, Content_Type="text/plain")[0], 415)
        self.assertFalse(os.path.exists(self.path("data", "review.csv")))

    def test_the_page_may_only_load_what_comes_with_it(self):
        self.assertEqual(self.ask("GET", "/")[0], 200)
        rule = self.head["Content-Security-Policy"]
        self.assertIn("default-src 'none'", rule)
        self.assertNotIn("unsafe", rule)
        self.assertEqual(self.head["X-Content-Type-Options"], "nosniff")

    def test_only_the_editors_own_files_are_served(self):
        self.assertEqual(self.ask("GET", "/editor/app.js")[0], 200)
        self.assertIn("javascript", self.head["Content-Type"])
        for path in ("/editor/../review_tool.py", "/editor/..%2Freview_tool.py", "/editor/", "/board.json", "/editor/nothing.js",
                     "/map/../../board.json", "/map/other.jpg"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)


class Saving(Server):
    def test_a_correction_is_saved_and_the_lists_follow(self):
        code, got = self.save(ADD, dict(action="remove", side="top", id="tc1"))
        self.assertEqual((code, got["ok"]), (200, True))
        self.assertEqual([r["id"] for r in self.state()["review"]], ["ta1", "tc1"])
        self.assertEqual(self.read("data/vias.csv").count("\n"), 3)
        self.assertEqual(self.read("data/components.csv").count("\n"), 1)
        self.assertIn("2 vias", " ".join(got["lists"]))
        self.save(ADD)
        self.assertIn("tc1", self.read("data/review.csv.bak"))

    def test_a_name_given_by_hand_goes_into_the_lists(self):
        self.assertEqual(self.state()["names"], {})
        code, got = self.save(dict(action="add", side="top", kind="part", id="ta1", x_mm="15", y_mm="7", w_mm="1.6", h_mm="0.8"),
                              dict(action="name", side="top", id="ta1", note="R12"))
        self.assertEqual((code, got["names"]), (200, {"tc1": "X1", "ta1": "R12"}))
        self.assertEqual(self.state()["names"], got["names"])
        self.assertIn("R12,top,15.00", self.read("data/components.csv"))
        for bad in ("", "R 12", "a" * 21, "R1;"):
            code, got = self.save(dict(action="name", side="top", id="tc1", note=bad))
            self.assertEqual(code, 400, bad)
            self.assertIn("name", got["reason"])

    def test_a_list_changed_elsewhere_is_not_overwritten(self):
        base = self.state()["version"]
        self.save(ADD)
        code, got = self.ask("POST", "/api/review", dict(base=base, rows=[]))
        self.assertEqual((code, got["ok"]), (409, False))
        self.assertIn("ta1", self.read("data/review.csv"))

    def test_rows_that_make_no_sense_are_refused_with_the_reason(self):
        for change, word in ((dict(kind="hole"), "kind"), (dict(side="left"), "side"), (dict(x_mm="abc"), "x_mm"),
                             (dict(x_mm="nan"), "x_mm"), (dict(y_mm="900"), "y_mm"), (dict(w_mm="-1"), "w_mm"),
                             (dict(id="a b/c"), "id"), (dict(action="explode"), "action"), (dict(note=5), "note")):
            with self.subTest(change):
                code, got = self.save(dict(ADD, **change))
                self.assertEqual(code, 400)
                self.assertIn(word, got["reason"])
                self.assertIn("1", got["reason"])
        code, got = self.save(ADD, ADD)
        self.assertEqual(code, 400)
        self.assertIn("ta1", got["reason"])
        self.assertFalse(os.path.exists(self.path("data", "review.csv")))

    def test_a_body_that_is_no_list_is_refused(self):
        for body in (b"{", b"[]", b'{"base": "0", "rows": 3}', b'{"base": "0", "rows": [1]}'):
            self.assertEqual(self.ask("POST", "/api/review", body)[0], 400, body)
        self.assertEqual(self.ask("POST", "/api/other", {})[0], 404)

    def test_an_older_file_with_remarks_and_no_ids_is_kept(self):
        self.write("data/review.csv", "action,side,kind,id,x_mm,y_mm,w_mm,h_mm,note\n# checked by hand,,,,,,,,\nadd,top,via,,5,6,0.6,0.6,\n")
        rows = self.state()["review"]
        code, got = self.save(*rows)
        self.assertEqual(code, 200, got)
        self.assertIn("# checked by hand", self.read("data/review.csv"))

    def test_when_the_lists_cannot_be_written_the_correction_is_safe_and_the_fault_is_told(self):
        def broken(*_):
            raise OSError("disk full")
        self.tool.features().write_lists = broken
        with contextlib.redirect_stderr(io.StringIO()):          # the program prints the fault too
            code, got = self.save(ADD)
        self.assertEqual((code, got["ok"]), (200, True))
        self.assertIn("disk full", got["problem"])
        self.assertIn("ta1", self.read("data/review.csv"))

    def test_readings_are_saved_and_checked(self):
        def post(row):
            return self.ask("POST", "/api/probes", dict(base=self.state()["probe_version"], rows=[row]))
        self.assertEqual(post(PROBE)[0], 200)
        self.assertEqual(self.state()["probes"][0]["b_label"], "U1 pin 2")
        for change, word in ((dict(result="maybe"), "result"), (dict(a_x_mm=""), "a_x_mm"), (dict(b_side="x"), "b_side"),
                             (dict(ohms="much"), "ohms")):
            code, got = post(dict(PROBE, **change))
            self.assertEqual(code, 400)
            self.assertIn(word, got["reason"])


    def test_measurements_are_saved_and_checked(self):
        def post(**change):
            return self.ask("POST", "/api/measurements", dict(base=self.state()["measurement_version"], rows=[dict(VOLTS, **change)]))
        self.assertEqual(post()[0], 200)
        self.assertEqual(self.state()["measurements"], [VOLTS])
        for good in (dict(value=""), dict(value="OL"), dict(value="-0.6"), dict(expected=">5"), dict(expected=""), dict(value="4.7e6"),
                     dict(ref_side="", ref_x_mm="", ref_y_mm="", ref_label="")):
            self.assertEqual(post(**good)[0], 200, good)
        for change, word in ((dict(what="magic"), "what"), (dict(x_mm=""), "x_mm"), (dict(value="much"), "value"), (dict(value="nan"), "value"),
                             (dict(expected="~5"), "expected"), (dict(side="x"), "side"), (dict(ref_x_mm="999"), "ref_x_mm")):
            code, got = post(**change)
            self.assertEqual(code, 400, change)
            self.assertIn(word, got["reason"])


class Checking(Server):
    def graph(self):
        G = self.load("trace_graph")
        g = G.Graph()
        g.spots = []
        for side in G.SIDES:
            g.clear[side] = 9
        self.tool.TRACER.get = lambda: (G, g)
        return g

    def test_the_list_of_places_to_measure_is_made_by_the_server(self):
        self.write("data/known-pads.csv", "ref,pad,side,x_mm,y_mm,w_mm,h_mm,net,function\nU1,1,top,3,3,0.6,0.6,,VDD\nU1,2,top,3,8,0.6,0.6,,VSS\n")
        g = self.graph()
        S = self.load("trace_graph").Spot
        g.spots = [S("U1 pin 1", "pin", ("top",), 3, 3, 0.6, 0.6, ref="U1", pin="1"), S("U1 pin 2", "pin", ("top",), 3, 8, 0.6, 0.6, ref="U1", pin="2")]
        for n, s in enumerate(g.spots, 1):
            s.node = n
            g.by_node[n] = s
        code, got = self.ask("GET", "/api/measure")
        self.assertEqual((code, got["ok"]), (200, True), got)
        self.assertEqual([(r["what"], r["label"], r["ref_label"]) for r in got["rows"]],
                         [("ohm", "U1 pin 1", "U1 pin 2"), ("dc", "U1 pin 1", "U1 pin 2")])
        got = self.ask("GET", "/api/measure?side=bottom&x=1&y=2&label=the%20shell")[1]
        self.assertEqual({r["ref_label"] for r in got["rows"]}, {"the shell"})

    def test_it_counts_how_many_readings_the_picture_agrees_with(self):
        """Every reading is one of three: the picture says the same, says something else, or shows no copper there."""
        G = self.load("trace_graph")
        g = G.Graph()
        for side in G.SIDES:
            g.clear[side] = 9
        g.before = {"M1": True, "M2": False}
        rows = [dict(PROBE, id=i, result=r) for i, r in (("M1", "connected"), ("M2", "connected"), ("M3", "open"))]
        self.assertEqual(self.ask("POST", "/api/probes", dict(base=self.state()["probe_version"], rows=rows))[0], 200)
        self.tool.TRACER.get = lambda: (G, g)
        code, said = self.ask("GET", "/api/problems")
        self.assertEqual(code, 200, said)
        self.assertEqual(said["readings"], dict(agree=1, disagree=1, unknown=1))


class Start(Server):
    LISTS = False

    def test_it_opens_without_any_list_and_says_what_is_next(self):
        got = self.state()
        self.assertEqual(got["auto"], [])
        self.assertEqual(got["board"]["name"], "test board")
        self.assertEqual([s["done"] for s in got["steps"]], [False] * len(got["steps"]))
        self.write("photos/a.jpg", "x")
        steps = self.state()["steps"]
        self.assertTrue(steps[0]["done"])
        self.assertIn("rectify_photo.py", steps[1]["command"])
        self.assertTrue(os.path.exists(os.path.join(SCRIPTS, "rectify_photo.py")))

    def test_a_map_that_is_not_there_yet(self):
        self.assertEqual(self.ask("GET", "/map/top.jpg")[0], 404)


class Port(Project):
    def test_a_taken_port_is_not_shared(self):
        tool = self.load("review_tool")
        one = tool.serve(0)
        self.addCleanup(one.server_close)
        port = one.server_address[1]
        with self.assertRaises(OSError):
            tool.serve(port)
        two = tool.serve_near(port)
        self.addCleanup(two.server_close)
        self.assertNotEqual(two.server_address[1], port)

    def test_a_port_asked_for_by_hand_is_not_changed_quietly(self):
        s = socket.socket()
        self.addCleanup(s.close)
        s.bind(("127.0.0.1", 0))
        s.listen()
        code, text = run("review_tool.py", "--no-browser", "--port", s.getsockname()[1], project=self.folder)
        self.assertNotEqual(code, 0)
        self.assertIn("in use", text)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
