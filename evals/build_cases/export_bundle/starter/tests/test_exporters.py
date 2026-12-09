from __future__ import annotations

import json
import os

from projkit import UnsafePath, export_json, export_markdown
from projkit.redact import REDACTED
from tests.support import WorkspaceCase


class ExportJsonTests(WorkspaceCase):
    def test_document_shape(self) -> None:
        project = self.sample_project()
        doc = json.loads(export_json(project, self.tmp / "out.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(doc), ["contents", "manifest"])
        self.assertEqual(doc["manifest"]["kind"], "json-export")
        self.assertEqual(doc["contents"]["assets/map.png"]["encoding"], "base64")
        self.assertEqual(doc["contents"]["notes/day-1.md"]["encoding"], "utf-8")

    def test_settings_are_redacted(self) -> None:
        project = self.sample_project()
        raw = export_json(project, self.tmp / "out.json").read_text(encoding="utf-8")
        self.assertNotIn("tok-live-123", raw)
        doc = json.loads(raw)
        self.assertEqual(doc["manifest"]["settings"]["sync"]["api_token"], REDACTED)
        self.assertEqual(doc["manifest"]["settings"]["theme"], "dark")
        self.assertNotIn("local", doc["manifest"]["settings"])
        self.assertNotIn("dev-4471", raw)

    def test_reproducible(self) -> None:
        project = self.sample_project()
        first = export_json(project, self.tmp / "a.json").read_bytes()
        self.clock.advance(days=3)
        second = export_json(project, self.tmp / "b.json").read_bytes()
        self.assertEqual(first, second)

    def test_crlf_survives(self) -> None:
        project = self.ws.create_project("P")
        project.write_note("win.md", "a\r\nb\r\n")
        doc = json.loads(export_json(project, self.tmp / "o.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["contents"]["notes/win.md"]["data"], "a\r\nb\r\n")

    def test_refuses_symlink_escape_and_keeps_previous_export(self) -> None:
        project = self.sample_project()
        dest = self.tmp / "out.json"
        dest.write_bytes(b"previous export")
        outside = self.tmp / "outside.txt"
        outside.write_text("not yours", encoding="utf-8")
        os.symlink(outside, project.root / "notes" / "zz-link.md")
        with self.assertRaises(UnsafePath):
            export_json(project, dest)
        self.assertEqual(dest.read_bytes(), b"previous export")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["out.json", "outside.txt", "ws"])


class ExportMarkdownTests(WorkspaceCase):
    def test_renders_notes_and_assets(self) -> None:
        project = self.sample_project()
        text = export_markdown(project, self.tmp / "p.md").read_text(encoding="utf-8")
        self.assertIn("project: Field notes", text)
        self.assertIn("## Day 1", text)
        self.assertIn("- assets/map.png (264 bytes)", text)
        self.assertNotIn("tok-live-123", text)
        self.assertIn(REDACTED, text)
