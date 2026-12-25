"""Shared by the tests: a throwaway project folder, and running a script in it."""

import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
MODULES = [f[:-3] for f in os.listdir(SCRIPTS) if f.endswith(".py")]


def run(script, *args, project=None, env=None, timeout=120):
    """Run a script the way a person does. Returns (exit code, everything it printed)."""
    full = {k: v for k, v in os.environ.items() if not k.startswith("PCB_")}
    full.update(PYTHONIOENCODING="utf-8", **(env or {}))
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + [str(a) for a in args], cwd=str(project or tempfile.gettempdir()),
                       env=full, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    return r.returncode, r.stdout + r.stderr


class Project(unittest.TestCase):
    """Each test gets its own project folder. self.load("name") imports a script as if run in that folder."""
    CONFIG = {"name": "test board", "width_mm": 20.0, "height_mm": 15.0}

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="pcb-test-")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.write("board.json", json.dumps(self.CONFIG))
        old = os.environ.get("PCB_PROJECT")
        os.environ["PCB_PROJECT"] = self.folder
        self.addCleanup(lambda: os.environ.pop("PCB_PROJECT") if old is None else os.environ.__setitem__("PCB_PROJECT", old))
        self.forget()
        self.addCleanup(self.forget)

    @staticmethod
    def forget():
        """The scripts read the project folder when they are imported: import them afresh for each test."""
        for name in MODULES:
            sys.modules.pop(name, None)

    def load(self, name):
        return importlib.import_module(name)

    def path(self, *parts):
        return os.path.join(self.folder, *parts)

    def write(self, name, content):
        path = self.path(*name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def read(self, name):
        with open(self.path(*name.split("/")), encoding="utf-8") as fh:
            return fh.read()
