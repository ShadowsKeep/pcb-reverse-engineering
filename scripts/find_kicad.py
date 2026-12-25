"""Find the Python that comes with KiCad: only that one can write board files."""

import glob
import importlib.util
import os
import re
import subprocess
import sys

PLACES = (r"C:\Program Files\KiCad\*\bin\python.exe",
          os.path.expandvars(r"%LOCALAPPDATA%\Programs\KiCad\*\bin\python.exe"),
          "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3")


def kicad_python():
    """Its path, the newest version first, or None. KICAD_PYTHON says where it is if it is somewhere else."""
    given = os.environ.get("KICAD_PYTHON")
    if given:
        return given if os.path.exists(given) else None
    found = [p for place in PLACES for p in glob.glob(place)]
    if found:
        return max(found, key=lambda p: [int(n) for n in re.findall(r"\d+", os.path.dirname(p))])
    return sys.executable if importlib.util.find_spec("pcbnew") else None      # on Linux the system's Python has it


def run_again(script):
    """Run this script once more with KiCad's own Python. Returns its exit code."""
    python = kicad_python()
    if not python or os.environ.get("PCB_IN_KICAD"):
        sys.exit("This step needs KiCad 8 or newer (https://www.kicad.org). If it is installed in an unusual place, set "
                 "KICAD_PYTHON to the python program in KiCad's own folder.")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON") or k == "PYTHONIOENCODING"}
    return subprocess.run([python, os.path.abspath(script)] + sys.argv[1:], env=dict(env, PCB_IN_KICAD="1")).returncode
