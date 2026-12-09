"""Smoke tests for the core flows (kept self-contained on purpose)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import projkit
from projkit import FrozenClock, SequentialIds, Workspace, export_json, import_json, verify_artifact
from projkit.redact import REDACTED

T0 = datetime(2031, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


class StarterSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="projkit-smoke-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.clock = FrozenClock(T0)
        self.ws = Workspace(self.tmp / "ws", clock=self.clock, id_factory=SequentialIds())

    def test_version_and_public_names(self) -> None:
        self.assertEqual(projkit.__version__, "2.4.0")
        for name in projkit.__all__:
            self.assertTrue(hasattr(projkit, name), name)

    def test_create_and_reopen_project(self) -> None:
        project = self.ws.create_project("  Field   notes ")
        self.assertEqual(project.id, "p-000000000001")
        self.assertEqual(project.name, "Field notes")
        again = self.ws.open_project(project.id)
        self.assertEqual(again.name, "Field notes")
        self.assertEqual(again.created_at, "2031-01-02T03:04:05Z")

    def test_notes_and_assets(self) -> None:
        project = self.ws.create_project("P")
        self.assertEqual(project.write_note("a", "# Alpha\nbody\n"), "notes/a.md")
        self.assertEqual(project.add_asset("img/x.bin", b"\x00\x01"), "assets/img/x.bin")
        self.assertEqual(project.iter_files(), ["assets/img/x.bin", "notes/a.md"])
        self.assertEqual(project.notes()[0].title, "Alpha")
        self.assertEqual(project.read_bytes("assets/img/x.bin"), b"\x00\x01")

    def test_json_export_round_trip(self) -> None:
        project = self.ws.create_project("P", settings={"theme": "light", "password": "pw"})
        project.write_note("a.md", "hello\r\nworld\r\n")
        dest = export_json(project, self.tmp / "p.json")
        raw = dest.read_text(encoding="utf-8")
        self.assertNotIn('"pw"', raw)
        self.assertIn(REDACTED, raw)
        self.assertTrue(verify_artifact(dest).ok)
        other = Workspace(self.tmp / "other", clock=self.clock, id_factory=SequentialIds(start=9))
        copy = import_json(other, dest)
        self.assertEqual(copy.read_bytes("notes/a.md"), b"hello\r\nworld\r\n")
        self.assertEqual(copy.settings, {"theme": "light"})

    def test_list_projects_sorted_by_name(self) -> None:
        self.ws.create_project("beta")
        self.ws.create_project("Alpha")
        self.assertEqual([p.name for p in self.ws.list_projects()], ["Alpha", "beta"])

    def test_audit_records_creation(self) -> None:
        project = self.ws.create_project("P")
        entries = self.ws.audit.entries(action="project.create")
        self.assertEqual(entries[0]["project_id"], project.id)

    def test_project_json_is_canonical(self) -> None:
        project = self.ws.create_project("Ünïcode")
        raw = (project.root / "project.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(raw)["name"], "Ünïcode")
        self.assertIn("Ünïcode", raw)
        self.assertTrue(raw.endswith("}\n"))


if __name__ == "__main__":
    unittest.main()
