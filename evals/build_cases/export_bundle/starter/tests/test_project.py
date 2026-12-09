from __future__ import annotations

import json
import os

from projkit import Conflict, LockTimeout, NotFound, Project, UnsafePath, ValidationError
from projkit.project import editor_text
from tests.support import PNG_BYTES, WorkspaceCase


class ProjectTests(WorkspaceCase):
    def test_layout_on_disk(self) -> None:
        project = self.ws.create_project("P")
        names = sorted(p.name for p in project.root.iterdir())
        self.assertEqual(names, [".projkit", "assets", "notes", "project.json"])
        doc = json.loads((project.root / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["schema_version"], 3)
        self.assertEqual(doc["id"], project.id)

    def test_initialize_twice_conflicts(self) -> None:
        project = self.ws.create_project("P")
        with self.assertRaises(Conflict):
            Project.initialize(project.root, project_id=project.id, name="again", clock=self.clock)

    def test_write_note_keeps_bytes_exactly(self) -> None:
        project = self.ws.create_project("P")
        rel = project.write_note("win.md", "﻿one\r\ntwo\r\n")
        self.assertEqual(project.read_bytes(rel), "﻿one\r\ntwo\r\n".encode("utf-8"))
        self.assertEqual(project.read_text(rel), "one\ntwo\n")
        self.assertEqual(project.notes()[0].text, "one\ntwo\n")

    def test_editor_text(self) -> None:
        self.assertEqual(editor_text(b"a\rb\r\nc\n"), "a\nb\nc\n")

    def test_note_titles(self) -> None:
        project = self.ws.create_project("P")
        project.write_note("a.md", "# Heading\nbody")
        project.write_note("b.md", "no heading")
        project.write_note("sub/c.md", "")
        self.assertEqual([n.title for n in project.notes()], ["Heading", "b", "c"])

    def test_assets(self) -> None:
        project = self.ws.create_project("P")
        project.add_asset("img/map.png", PNG_BYTES)
        [asset] = project.assets()
        self.assertEqual((asset.path, asset.name, asset.size), ("assets/img/map.png", "img/map.png", len(PNG_BYTES)))
        self.assertEqual(project.file_info("assets/img/map.png").size, len(PNG_BYTES))

    def test_unicode_names(self) -> None:
        project = self.ws.create_project("P")
        rel = project.write_note("Zürich/café.md", "x")
        self.assertEqual(rel, "notes/Zürich/café.md")
        self.assertEqual(project.iter_files(), ["notes/Zürich/café.md"])

    def test_writes_are_confined(self) -> None:
        project = self.ws.create_project("P")
        for bad in ("../escape.md", "/abs.md", "a/../../b.md"):
            with self.subTest(bad=bad), self.assertRaises(UnsafePath):
                project.write_note(bad, "x")
        self.assertFalse((self.tmp / "escape.md").exists())

    def test_reading_through_symlink_outside_is_refused(self) -> None:
        project = self.ws.create_project("P")
        outside = self.tmp / "outside.txt"
        outside.write_text("secret", encoding="utf-8")
        os.symlink(outside, project.root / "notes" / "link.md")
        self.assertIn("notes/link.md", project.iter_files())
        with self.assertRaises(UnsafePath):
            project.read_bytes("notes/link.md")

    def test_read_missing_and_internal(self) -> None:
        project = self.ws.create_project("P")
        with self.assertRaises(NotFound):
            project.read_bytes("notes/missing.md")
        with self.assertRaises(UnsafePath):
            project.read_bytes("project.json")

    def test_delete_file(self) -> None:
        project = self.ws.create_project("P")
        rel = project.write_note("a.md", "x")
        project.delete_file(rel)
        self.assertEqual(project.iter_files(), [])
        with self.assertRaises(NotFound):
            project.delete_file(rel)

    def test_settings_update_and_copy(self) -> None:
        project = self.ws.create_project("P", settings={"theme": "dark", "font": "mono"})
        project.update_settings({"theme": "light", "font": None, "sync": {"on": True}})
        self.assertEqual(project.settings, {"theme": "light", "sync": {"on": True}})
        project.settings["theme"] = "mutated"
        self.assertEqual(Project.load(project.root, clock=self.clock).settings["theme"], "light")
        with self.assertRaises(ValidationError):
            project.update_settings(["nope"])  # type: ignore[arg-type]

    def test_updated_at_follows_clock(self) -> None:
        project = self.ws.create_project("P")
        self.clock.advance(hours=2)
        project.write_note("a.md", "x")
        self.assertEqual(project.updated_at, "2031-05-04T10:30:00Z")
        self.assertEqual(project.created_at, "2031-05-04T08:30:00Z")

    def test_rename(self) -> None:
        project = self.ws.create_project("P")
        project.rename("  New   name ")
        self.assertEqual(self.ws.open_project(project.id).name, "New name")
        with self.assertRaises(ValidationError):
            project.rename("   ")

    def test_writes_respect_project_lock(self) -> None:
        project = self.ws.create_project("P")
        with project.lock():
            with self.assertRaises(LockTimeout):
                project.write_note("a.md", "x")
        project.write_note("a.md", "x")
