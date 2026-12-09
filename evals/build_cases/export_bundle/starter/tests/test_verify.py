from __future__ import annotations

import json
import zipfile

from projkit import export_json, verify_artifact
from projkit.manifest import build_manifest, file_entry
from projkit.redact import redact_settings
from tests.support import WorkspaceCase


class VerifyTests(WorkspaceCase):
    def cloud_bundle(self, *, tamper: str | None = None, extra: str | None = None, drop: str | None = None):
        """A bundle as projkit cloud's "Download project" produces it."""
        project = self.sample_project()
        files = {rel: project.read_bytes(rel) for rel in project.iter_files()}
        manifest = build_manifest(
            "bundle", project, [file_entry(r, d) for r, d in files.items()],
            settings=redact_settings(project.settings),
        )
        path = self.tmp / "cloud.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            for rel, data in files.items():
                if rel == drop:
                    continue
                zf.writestr("files/" + rel, b"tampered" if rel == tamper else data)
            if extra:
                zf.writestr(extra, b"?")
        return path

    def test_json_export_ok(self) -> None:
        report = verify_artifact(export_json(self.sample_project(), self.tmp / "p.json"))
        self.assertEqual((report.kind, report.ok, report.files), ("json-export", True, 3))

    def test_cloud_bundle_ok(self) -> None:
        report = verify_artifact(self.cloud_bundle())
        self.assertEqual(report.problems, [])
        self.assertEqual((report.kind, report.files), ("bundle", 3))

    def test_bundle_problems(self) -> None:
        self.assertIn("notes/day-1.md: size 8 != 33",
                      verify_artifact(self.cloud_bundle(tamper="notes/day-1.md")).problems)
        self.assertIn("notes/day-1.md: missing from archive",
                      verify_artifact(self.cloud_bundle(drop="notes/day-1.md")).problems)
        self.assertIn("unexpected archive member: files/../evil",
                      verify_artifact(self.cloud_bundle(extra="files/../evil")).problems)

    def test_manifest_must_come_first(self) -> None:
        path = self.tmp / "late.zip"
        with zipfile.ZipFile(self.cloud_bundle()) as src, zipfile.ZipFile(path, "w") as dst:
            for name in sorted(src.namelist()):
                dst.writestr(name, src.read(name))
        self.assertEqual(verify_artifact(path).problems, ["manifest.json is not the first archive member"])

    def test_bundle_with_wrong_manifest(self) -> None:
        path = self.tmp / "b.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("manifest.json", json.dumps({"version": 1, "files": []}))
        report = verify_artifact(path)
        self.assertFalse(report.ok)
        self.assertIn("schema_version", report.problems[0])

    def test_bundle_without_manifest(self) -> None:
        path = self.tmp / "b.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("files/notes/a.md", "x")
        self.assertEqual(verify_artifact(path).problems, ["manifest.json missing"])

    def test_json_tampered(self) -> None:
        dest = export_json(self.sample_project(), self.tmp / "p.json")
        doc = json.loads(dest.read_text(encoding="utf-8"))
        doc["contents"]["notes/day-1.md"]["data"] = "changed"
        dest.write_text(json.dumps(doc), encoding="utf-8")
        self.assertFalse(verify_artifact(dest).ok)

    def test_garbage_and_missing(self) -> None:
        junk = self.tmp / "junk"
        junk.write_bytes(b"\x00junk")
        self.assertFalse(verify_artifact(junk).ok)
        self.assertEqual(verify_artifact(self.tmp / "missing").problems, ["not a file"])
