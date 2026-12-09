from __future__ import annotations

import os

from projkit import ValidationError
from projkit.doctor import check_project
from projkit.search import search
from tests.support import WorkspaceCase


class SearchTests(WorkspaceCase):
    def test_line_numbers_ignore_line_endings(self) -> None:
        project = self.ws.create_project("P")
        project.write_note("win.md", "alpha\r\nBeta\r\ngamma\r\n")
        project.write_note("unix.md", "alpha\nbeta\n")
        hits = search(project, "BETA")
        self.assertEqual([(h.path, h.line, h.text) for h in hits],
                         [("notes/unix.md", 2, "beta"), ("notes/win.md", 2, "Beta")])

    def test_unicode_folding(self) -> None:
        project = self.ws.create_project("P")
        project.write_note("a.md", "Straße in Zürich")
        self.assertEqual(len(search(project, "zürich")), 1)
        self.assertEqual(len(search(project, "STRASSE")), 1)

    def test_limit_and_validation(self) -> None:
        project = self.ws.create_project("P")
        project.write_note("a.md", "x\n" * 10)
        self.assertEqual(len(search(project, "x", limit=3)), 3)
        with self.assertRaises(ValidationError):
            search(project, "  ")
        with self.assertRaises(ValidationError):
            search(project, "x", limit=0)


class DoctorTests(WorkspaceCase):
    def test_reports_secrets_symlinks_and_strays(self) -> None:
        project = self.sample_project()
        project.write_note("empty.md", "  \n")
        outside = self.tmp / "outside.txt"
        outside.write_text("x", encoding="utf-8")
        os.symlink(outside, project.root / "notes" / "link.md")
        (project.root / "scratch.txt").write_text("x", encoding="utf-8")
        report = check_project(project)
        self.assertFalse(report.ok)
        self.assertEqual(report.errors, ["notes/link.md points outside the project; exports will fail"])
        self.assertIn("setting sync.api_token holds a secret; it will be redacted on export", report.warnings)
        self.assertIn("notes/empty.md is empty", report.warnings)
        self.assertIn("scratch.txt is not part of the project layout and is ignored", report.warnings)

    def test_clean_project(self) -> None:
        project = self.ws.create_project("P")
        project.write_note("a.md", "hello")
        report = check_project(project)
        self.assertTrue(report.ok)
        self.assertEqual(report.warnings, [])
