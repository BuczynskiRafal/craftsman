"""Shared fixtures for the test-suite."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from projkit import FrozenClock, SequentialIds, Workspace

T0 = datetime(2031, 5, 4, 8, 30, tzinfo=timezone.utc)

PNG_BYTES = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]) + bytes(range(256))


class WorkspaceCase(unittest.TestCase):
    """A fresh workspace in a temp dir, a frozen clock and sequential ids."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="projkit-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.clock = FrozenClock(T0)
        self.ws = Workspace(self.tmp / "ws", clock=self.clock, id_factory=SequentialIds())

    def other_workspace(self, name: str = "other") -> Workspace:
        return Workspace(self.tmp / name, clock=self.clock, id_factory=SequentialIds(start=0x100))

    def sample_project(self, name: str = "Field notes"):
        project = self.ws.create_project(
            name,
            settings={
                "theme": "dark",
                "sync": {"endpoint": "https://sync.example.invalid", "api_token": "tok-live-123"},
                "local": {"cache_dir": "/home/ana/.cache/projkit", "device_id": "dev-4471"},
            },
        )
        project.write_note("day-1.md", "# Day 1\n\nArrived at the station.\n")
        project.write_note("lists/todo.md", "- buy film\n- call Ana\n")
        project.add_asset("map.png", PNG_BYTES)
        return project
