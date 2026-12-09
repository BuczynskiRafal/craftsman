from __future__ import annotations

import copy
import unittest

from projkit import ManifestError
from projkit.manifest import (
    SCHEMA_VERSION,
    build_manifest,
    file_entry,
    upgrade_project_doc,
    validate_manifest,
)
from projkit.redact import redact_settings
from tests.support import WorkspaceCase


class ProjectDocTests(unittest.TestCase):
    BASE = {"id": "p-000000000001", "created_at": "2031-01-01T00:00:00Z", "updated_at": "2031-01-01T00:00:00Z"}

    def test_upgrades_schema_1(self) -> None:
        doc = upgrade_project_doc({**self.BASE, "title": "Old", "config": {"a": 1}})
        self.assertEqual(doc["name"], "Old")
        self.assertEqual(doc["settings"], {"a": 1})
        self.assertEqual(doc["schema_version"], SCHEMA_VERSION)

    def test_upgrades_schema_2(self) -> None:
        doc = upgrade_project_doc({**self.BASE, "schema_version": 2, "name": "N", "config": {"b": 2}})
        self.assertEqual(doc["settings"], {"b": 2})

    def test_refuses_newer_schema(self) -> None:
        with self.assertRaises(ManifestError):
            upgrade_project_doc({**self.BASE, "schema_version": SCHEMA_VERSION + 1, "name": "N"})

    def test_requires_keys(self) -> None:
        with self.assertRaises(ManifestError):
            upgrade_project_doc({"schema_version": 3, "name": "N"})


class ArtifactManifestTests(WorkspaceCase):
    def manifest(self) -> dict:
        project = self.sample_project()
        entries = [file_entry(rel, project.read_bytes(rel)) for rel in reversed(project.iter_files())]
        return build_manifest("bundle", project, entries, settings=redact_settings(project.settings))

    def test_build_sorts_files_and_carries_schema(self) -> None:
        manifest = self.manifest()
        self.assertEqual(manifest["schema_version"], SCHEMA_VERSION)
        self.assertEqual(manifest["kind"], "bundle")
        self.assertEqual([e["path"] for e in manifest["files"]],
                         ["assets/map.png", "notes/day-1.md", "notes/lists/todo.md"])
        self.assertEqual(manifest["project"]["name"], "Field notes")
        self.assertIs(validate_manifest(manifest, kind="bundle"), manifest)

    def test_validate_rejects_newer_and_older_schema(self) -> None:
        for version in (SCHEMA_VERSION + 1, 2, "3", None, True):
            bad = copy.deepcopy(self.manifest())
            bad["schema_version"] = version
            with self.subTest(version=version), self.assertRaises(ManifestError):
                validate_manifest(bad)

    def test_validate_rejects_kind_mismatch(self) -> None:
        with self.assertRaises(ManifestError):
            validate_manifest(self.manifest(), kind="json-export")

    def test_validate_rejects_unsafe_or_duplicate_paths(self) -> None:
        for path in ("../x", "/abs", "notes/../../x", "project.json"):
            bad = copy.deepcopy(self.manifest())
            bad["files"][0]["path"] = path
            with self.subTest(path=path), self.assertRaises(ManifestError):
                validate_manifest(bad)
        dup = copy.deepcopy(self.manifest())
        dup["files"].append(dict(dup["files"][0]))
        with self.assertRaises(ManifestError):
            validate_manifest(dup)

    def test_validate_rejects_bad_hash_and_size(self) -> None:
        for key, value in (("sha256", "nothex"), ("size", -1), ("size", "3")):
            bad = copy.deepcopy(self.manifest())
            bad["files"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ManifestError):
                validate_manifest(bad)

    def test_build_rejects_unknown_kind(self) -> None:
        project = self.ws.create_project("P")
        with self.assertRaises(ManifestError):
            build_manifest("tarball", project, [], settings={})


if __name__ == "__main__":
    unittest.main()
