from __future__ import annotations

import json

from projkit import ManifestError, ProjkitError, UnsafePath, export_json, import_json
from projkit.manifest import SCHEMA_VERSION
from tests.support import PNG_BYTES, WorkspaceCase


class ImportJsonTests(WorkspaceCase):
    def exported(self) -> dict:
        project = self.sample_project()
        project.write_note("win.md", "a\r\nb\r\n")
        return json.loads(export_json(project, self.tmp / "p.json").read_text(encoding="utf-8"))

    def write(self, doc: dict) -> str:
        path = self.tmp / "edited.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return str(path)

    def test_round_trip(self) -> None:
        self.exported()
        other = self.other_workspace()
        copy = import_json(other, self.tmp / "p.json")
        self.assertEqual(copy.id, "p-000000000100")
        self.assertEqual(copy.name, "Field notes")
        self.assertEqual(copy.read_bytes("assets/map.png"), PNG_BYTES)
        self.assertEqual(copy.read_bytes("notes/win.md"), b"a\r\nb\r\n")
        self.assertEqual(copy.settings, {"theme": "dark", "sync": {"endpoint": "https://sync.example.invalid"}})
        self.assertEqual(other.audit.entries(action="project.import")[0]["project_id"], copy.id)

    def test_rejects_traversal_and_leaves_nothing(self) -> None:
        doc = self.exported()
        entry = dict(doc["manifest"]["files"][0], path="../../escaped.md")
        doc["manifest"]["files"].append(entry)
        doc["contents"]["../../escaped.md"] = doc["contents"][doc["manifest"]["files"][0]["path"]]
        other = self.other_workspace()
        with self.assertRaises(ManifestError):
            import_json(other, self.write(doc))
        self.assertEqual(other.list_projects(), [])
        self.assertFalse((self.tmp / "escaped.md").exists())

    def test_rejects_files_outside_content_dirs(self) -> None:
        doc = self.exported()
        first = doc["manifest"]["files"][0]
        doc["contents"]["readme.txt"] = doc["contents"].pop(first["path"])
        first["path"] = "readme.txt"
        doc["manifest"]["files"].sort(key=lambda e: e["path"])
        other = self.other_workspace()
        with self.assertRaises(ProjkitError):
            import_json(other, self.write(doc))
        self.assertEqual(other.list_projects(), [])

    def test_rejects_newer_schema(self) -> None:
        doc = self.exported()
        doc["manifest"]["schema_version"] = SCHEMA_VERSION + 1
        with self.assertRaises(ManifestError):
            import_json(self.other_workspace(), self.write(doc))

    def test_hash_mismatch_cleans_up_staging(self) -> None:
        doc = self.exported()
        doc["contents"]["notes/win.md"]["data"] = "tampered"
        other = self.other_workspace()
        with self.assertRaises(ManifestError):
            import_json(other, self.write(doc))
        self.assertEqual(other.list_projects(), [])
        self.assertEqual(list((other.internal / "staging").iterdir()), [])

    def test_not_json(self) -> None:
        path = self.tmp / "junk.json"
        path.write_bytes(b"\x00\x01junk")
        with self.assertRaises(ManifestError):
            import_json(self.other_workspace(), path)

    def test_unsafe_path_error_type(self) -> None:
        self.assertTrue(issubclass(UnsafePath, ProjkitError))
