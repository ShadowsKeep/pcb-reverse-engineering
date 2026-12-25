"""Run every step on a drawn demo board and compare the result with the known answer.

  python tests/road.py <folder> [--mask blue] [--seed 2]     draw the board, run the steps, print the score
  python tests/road.py <folder> --score                      only compare what is already there
  ... --must                                                 fail when the score is not good enough

It takes a few minutes, so it is not one of the unit tests.
"""

import argparse
import csv
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")

def run(project, script, *args, ok=True):
    """Run one script in a project folder. Returns what it printed."""
    env = dict(os.environ, PCB_PROJECT=str(project), PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args), cwd=str(project), env=env,
                       capture_output=True, text=True, encoding="utf-8")
    if ok and r.returncode:
        raise RuntimeError("%s failed:\n%s%s" % (script, r.stdout, r.stderr))
    return r.stdout + r.stderr


def rows(project, name):
    path = os.path.join(str(project), "data", name)
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def truth(project):
    with open(os.path.join(str(project), "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)


def pair_up(found, real, reach):
    """Match found spots to real ones, nearest first. Returns (pairs, missed, invented)."""
    near = sorted((math.hypot(f["x"] - r["x"], f["y"] - r["y"]), i, j) for i, f in enumerate(found) for j, r in enumerate(real))
    used_f, used_r, pairs = set(), set(), []
    for d, i, j in near:
        if d > reach:
            break
        if i not in used_f and j not in used_r:
            used_f.add(i)
            used_r.add(j)
            pairs.append((found[i], real[j], d))
    return pairs, [r for j, r in enumerate(real) if j not in used_r], [f for i, f in enumerate(found) if i not in used_f]


def spots(project, side, kind):
    return [dict(id=r["id"], x=float(r["x_mm"]), y=float(r["y_mm"]), w=float(r["w_mm"]), h=float(r["h_mm"]))
            for r in rows(project, "features-auto.csv") if r["side"] == side and r["kind"] == kind]


def score(project):
    t = truth(project)
    out = {}
    for side in ("top", "bottom"):
        for kind, real, reach in (("via", t["vias"], 0.35),
                                  ("testpad", [q for q in t["testpads"] if q["side"] == side], 0.4),
                                  ("part", [q for q in t["parts"] if q["side"] == side and q["ref"] not in ("J1", "U1", "U2")], 0.8)):
            pairs, missed, invented = pair_up(spots(project, side, kind), real, reach)
            out[side, kind] = dict(right=len(pairs), of=len(real), missed=missed, invented=invented,
                                   off=max([p[2] for p in pairs] or [0]))
    return out


def net_score(project):
    """Every pair of pins that belongs together, against the pairs the net list puts together."""
    t = truth(project)
    net_of = {}
    for r in rows(project, "nets-auto.csv"):
        if r["net_auto"]:
            for side in ("top", "bottom") if r["side"] == "both" else (r["side"],):
                net_of.setdefault(side, []).append(dict(x=float(r["x_mm"]), y=float(r["y_mm"]), net=r["net_auto"]))
    said = {}
    for p in t["pads"]:
        sides = ("top", "bottom") if p["side"] == "both" else (p["side"],)
        near = [(math.hypot(q["x"] - p["x"], q["y"] - p["y"]), q["net"]) for s in sides for q in net_of.get(s, ())]
        said[p["name"]] = min(near)[1] if near and min(near)[0] < 0.4 else None
    names = sorted(said)
    real = {q["name"]: q["net"] for q in t["pads"]}
    right = wrong = missed = 0
    bad = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            together, should = said[a] is not None and said[a] == said[b], real[a] == real[b]
            right += together and should
            wrong += together and not should
            if together and not should:
                bad.append("%s+%s" % (a, b))
            missed += should and not together
    whole = {}
    for n in names:
        whole.setdefault(real[n], set()).add(said[n])
    return dict(bad=bad, right=right, wrong=wrong, missed=missed, pads=len(names), found=sum(v is not None for v in said.values()),
                nets=len(whole), whole=sum(len(v) == 1 and None not in v for v in whole.values()),
                broken=sorted(n for n, v in whole.items() if len(v) > 1 or None in v))


def report(project):
    n = net_score(project)
    print("nets   %d of %d in one piece; pin pairs: %d right, %d missed, %d wrong; pads found %d of %d   broken: %s"
          % (n["whole"], n["nets"], n["right"], n["missed"], n["wrong"], n["found"], n["pads"], " ".join(n["broken"])))
    if n["bad"]:
        print("       wrong:", " ".join(n["bad"][:12]))
    for (side, kind), s in score(project).items():
        print("%-6s %-8s %d of %d, invented %d, worst %.2f mm off   missed %s invented %s"
              % (side, kind, s["right"], s["of"], len(s["invented"]), s["off"],
                 [m.get("ref") or (m["net"], m["x"], m["y"]) for m in s["missed"]],
                 [(f["id"], round(f["x"], 1), round(f["y"], 1)) for f in s["invented"]]))


def failures(project):
    """What is not good enough. The demo board is a drawing, so nearly everything has to be right."""
    n, out = net_score(project), []
    if n["wrong"]:
        out.append("%d pairs of pins are joined that do not belong together" % n["wrong"])
    if n["right"] < 100:
        out.append("only %d pairs of pins were found together, at least 100 should be" % n["right"])
    for (side, kind), s in score(project).items():
        if s["right"] < s["of"] or s["invented"]:
            out.append("%s %s: %d of %d found, %d invented" % (side, kind, s["right"], s["of"], len(s["invented"])))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--mask", default="green")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--layout", help="a file with other traces for the board, as scripts/demo_board.json")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--must", action="store_true")
    a = ap.parse_args()
    folder = os.path.abspath(a.folder)
    if not a.score:
        sys.path.insert(0, SCRIPTS)
        import demo_board
        if a.layout:
            demo_board.LAYOUT = os.path.abspath(a.layout)
        demo_board.make(folder, a.mask, a.seed)
        print(run(folder, "run_steps.py", "--second-round", "--jobs", str(a.jobs)), flush=True)
        print(run(folder, "check_blocks.py"), flush=True)
    report(folder)
    bad = failures(folder) if a.must else []
    if bad:
        sys.exit("Not good enough:\n  " + "\n  ".join(bad))


if __name__ == "__main__":
    main()
