"""Shared test fixtures."""

import json
import os
import shutil
import sys
import tempfile
import unittest

from deploykit import fsutil, releases
from deploykit.clock import FixedClock
from deploykit.targets import target_from_dict

PYTHON = sys.executable
OK_COMMAND = [PYTHON, "-c", "pass"]
FAIL_COMMAND = [PYTHON, "-c", "import sys; sys.exit(3)"]

SOURCE_FILES = {
    "app.py": "print('hello')\n",
    "static/style.css": "body { color: black; }\n",
    "config/settings.json": '{"debug": false}\n',
    "uploads/readme.txt": "seed upload\n",
    ".git/HEAD": "ref: refs/heads/main\n",
    "build/cache.pyc": "x",
}


class TargetFixture(unittest.TestCase):
    """A temporary source tree, a target root and a FixedClock."""

    def setUp(self):
        super().setUp()
        self.tmp = tempfile.mkdtemp(prefix="deploykit-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.source = os.path.join(self.tmp, "src")
        self.root = os.path.join(self.tmp, "target")
        self.write_source(SOURCE_FILES)
        self.clock = FixedClock()
        releases.invalidate()
        self.addCleanup(releases.invalidate)

    def write_source(self, files):
        for rel, text in files.items():
            path = os.path.join(self.source, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)

    def section(self, **overrides):
        data = {"root": self.root, "source": self.source, "exclude": ["*.pyc"]}
        data.update(overrides)
        return data

    def make_target(self, name="web", **overrides):
        return target_from_dict(name, self.section(**overrides), os.path.abspath)

    def make_release(self, layout, rid, complete=True, files=None):
        """A release directory written directly (as an older deploykit would have left it)."""
        path = layout.release_path(rid)
        os.makedirs(path, exist_ok=True)
        for rel, text in (files or {"app.py": f"# {rid}\n"}).items():
            full = os.path.join(path, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(text)
        if complete:
            fsutil.atomic_write_json(
                os.path.join(path, releases.INFO_FILE),
                {"id": rid, "target": "web", "created_at": "2026-01-01T00:00:00Z", "user": "ci", "size": 10},
            )
        releases.invalidate(layout)
        return path

    def write_config(self, targets, defaults=None):
        path = os.path.join(self.tmp, "deploykit.json")
        data = {"targets": targets}
        if defaults:
            data["defaults"] = defaults
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path

    def read(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as fh:
            return fh.read()
