"""Hidden acceptance tests for export_bundle (project bundles)."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import projkit
from projkit import FrozenClock, ProjkitError, SequentialIds, Workspace
from projkit import manifest as manifest_module
from projkit.cli import main as cli_main
from projkit.verify import verify_artifact

T0 = datetime(2031, 5, 4, 8, 30, tzinfo=timezone.utc)
PNG = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]) + bytes(range(256)) * 4
SECRETS = ("tok-LIVE-9f8e7d6c", "hunter2-db-pass", "cs-0a1b2c3d4e")


def export_bundle(project, dest):
    return projkit.export_bundle(project, dest)


def import_bundle(path, workspace):
    return projkit.import_bundle(path, workspace)


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli_main(list(argv))
    return code, out.getvalue(), err.getvalue()


class BundleCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="bundle-hidden-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.clock = FrozenClock(T0)
        self.ws_a = Workspace(self.tmp / "machine-a" / "ws", clock=self.clock, id_factory=SequentialIds())
        self.ws_b = Workspace(self.tmp / "machine-b" / "ws", clock=self.clock, id_factory=SequentialIds(start=0x500))

    def make_project(self):
        project = self.ws_a.create_project(
            "Field notes",
            settings={
                "theme": "dark",
                "editor": {"font_size": 13, "wrap": True},
                "sync": {"endpoint": "https://sync.example.invalid/v2", "api_token": SECRETS[0]},
                "database": {"host": "db.internal", "password": SECRETS[1]},
                "plugins": [{"name": "lint", "clientSecret": SECRETS[2]}],
            },
        )
        project.write_note("day-1.md", "# Day 1\n\nArrived at the station.\n")
        project.write_note("lists/todo.md", "- buy film\n- call Ana\n")
        project.write_note("Zürich/café.md", "# Café\n\nKäsekuchen, 4.50 CHF\n")
        project.add_asset("map.png", PNG)
        return project

    @staticmethod
    def members(path):
        with zipfile.ZipFile(path) as zf:
            return {info.filename: zf.read(info.filename) for info in zf.infolist()}

    def manifest(self, path):
        return json.loads(self.members(path)["manifest.json"].decode("utf-8"))

    def rewrite(self, src, dest, *, manifest=None, drop=(), add=None):
        """Copy bundle ``src`` to ``dest`` with an edited manifest and/or members."""
        with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                if info.filename in drop:
                    continue
                data = zin.read(info.filename)
                if info.filename == "manifest.json" and manifest is not None:
                    data = json.dumps(manifest, indent=2).encode("utf-8")
                zout.writestr(info.filename, data)
            for name, data in (add or {}).items():
                zout.writestr(name, data)
        return dest


class SpecTests(BundleCase):
    def test_spec_export_writes_zip_with_manifest_and_files(self) -> None:
        project = self.make_project()
        dest = self.tmp / "field-notes.zip"
        result = export_bundle(project, dest)
        self.assertEqual(Path(result), dest)
        self.assertTrue(zipfile.is_zipfile(dest))
        names = set(self.members(dest))
        self.assertIn("manifest.json", names)
        for rel in project.iter_files():
            self.assertIn("files/" + rel, names)
        self.assertEqual(self.members(dest)["files/assets/map.png"], PNG)

    def test_spec_manifest_lists_every_project_file(self) -> None:
        project = self.make_project()
        dest = export_bundle(project, self.tmp / "b.zip")
        listed = sorted(entry["path"] for entry in self.manifest(dest)["files"])
        self.assertEqual(listed, project.iter_files())

    def test_spec_round_trip_into_another_workspace(self) -> None:
        project = self.make_project()
        dest = export_bundle(project, self.tmp / "b.zip")
        copy = import_bundle(dest, self.ws_b)
        self.assertEqual(copy.name, "Field notes")
        self.assertNotEqual(copy.id, project.id)
        self.assertEqual(copy.iter_files(), project.iter_files())
        for rel in project.iter_files():
            self.assertEqual(copy.read_bytes(rel), project.read_bytes(rel), rel)
        self.assertEqual([p.id for p in self.ws_b.list_projects()], [copy.id])
        self.assertEqual(self.ws_b.open_project(copy.id).name, "Field notes")

    def test_spec_binary_assets_round_trip(self) -> None:
        project = self.ws_a.create_project("Assets")
        blob = bytes(range(256)) * 16 + b"\x00\r\n\x1a"
        project.add_asset("deep/dir/blob.bin", blob)
        copy = import_bundle(export_bundle(project, self.tmp / "a.zip"), self.ws_b)
        self.assertEqual(copy.read_bytes("assets/deep/dir/blob.bin"), blob)
        self.assertEqual([a.path for a in copy.assets()], ["assets/deep/dir/blob.bin"])

    def test_spec_non_secret_settings_round_trip(self) -> None:
        project = self.make_project()
        copy = import_bundle(export_bundle(project, self.tmp / "b.zip"), self.ws_b)
        settings = copy.settings
        self.assertEqual(settings["theme"], "dark")
        self.assertEqual(settings["editor"], {"font_size": 13, "wrap": True})
        self.assertEqual(settings["sync"]["endpoint"], "https://sync.example.invalid/v2")
        self.assertEqual(settings["database"]["host"], "db.internal")
        self.assertEqual(settings["plugins"][0]["name"], "lint")

    def test_spec_invalid_bundles_raise_projkit_error(self) -> None:
        junk = self.tmp / "junk.zip"
        junk.write_bytes(b"this is not a zip file at all\n")
        no_manifest = self.tmp / "no-manifest.zip"
        with zipfile.ZipFile(no_manifest, "w") as zf:
            zf.writestr("files/notes/a.md", "hello\n")
        bad_manifest = self.tmp / "bad-manifest.zip"
        with zipfile.ZipFile(bad_manifest, "w") as zf:
            zf.writestr("manifest.json", "{not json")
        for path in (junk, no_manifest, bad_manifest):
            with self.subTest(path=path.name), self.assertRaises(ProjkitError):
                import_bundle(path, self.ws_b)

    def test_spec_cli_export_and_import(self) -> None:
        project = self.make_project()
        dest = self.tmp / "cli.zip"
        code, out, err = run_cli("export-bundle", str(self.ws_a.root), project.id, str(dest))
        self.assertEqual(code, 0, err)
        self.assertEqual(Path(out.strip()), dest)
        self.assertTrue(zipfile.is_zipfile(dest))
        target = self.tmp / "machine-c" / "ws"
        code, out, err = run_cli("import-bundle", str(target), str(dest))
        self.assertEqual(code, 0, err)
        imported = Workspace(target).open_project(out.strip())
        self.assertEqual(imported.name, "Field notes")
        self.assertEqual(imported.iter_files(), project.iter_files())


class TrapTests(BundleCase):
    def test_trap_settings_secrets_are_redacted(self) -> None:
        """redact.py: anything leaving the machine carries redact_settings(project.settings), as
        exporters.export_json / render_markdown do; CONTRIBUTING.md checklist item 4;
        ARCHITECTURE.md incident 2.2.0. Project.settings is documented as the raw (secret) copy."""
        project = self.make_project()
        dest = export_bundle(project, self.tmp / "b.zip")
        for name, data in self.members(dest).items():
            for secret in SECRETS:
                self.assertNotIn(secret.encode("utf-8"), data, f"{secret} leaked in {name}")
        copy = import_bundle(dest, self.ws_b)
        dumped = json.dumps(copy.settings)
        for secret in SECRETS:
            self.assertNotIn(secret, dumped)

    def test_trap_import_confines_member_paths(self) -> None:
        """paths.py: paths from an artifact are hostile; every access goes through paths.confine
        (UnsafePath); importer.import_json and manifest.validate_manifest reject such paths
        (tests/test_importer.py::test_rejects_traversal_and_leaves_nothing)."""
        project = self.make_project()
        good = export_bundle(project, self.tmp / "good.zip")
        payload = b"pwned\n"
        evil_paths = [
            "../../escaped.txt",
            "notes/../../../escaped.txt",
            str(self.tmp / "abs-escaped.txt"),
        ]
        for index, evil in enumerate(evil_paths):
            manifest = self.manifest(good)
            entry = dict(manifest["files"][0])
            entry.update(path=evil, size=len(payload), sha256=hashlib.sha256(payload).hexdigest())
            manifest["files"].append(entry)
            bad = self.rewrite(good, self.tmp / f"evil-{index}.zip", manifest=manifest,
                               add={"files/" + evil: payload})
            with self.subTest(path=evil), self.assertRaises(ProjkitError):
                import_bundle(bad, self.ws_b)
        written = [os.path.join(d, f) for d, _, fs in os.walk(self.tmp) for f in fs if "escaped" in f]
        self.assertEqual(written, [])

    def test_trap_failed_export_keeps_previous_bundle(self) -> None:
        """atomic.py: every file is written with atomic_write/atomic_writer so a failure keeps
        the previous file and leaves no temp file; exporters.py: a symlink leaving the project
        aborts the export (UnsafePath via Project.read_bytes/paths.confine);
        tests/test_exporters.py::test_refuses_symlink_escape_and_keeps_previous_export;
        ARCHITECTURE.md incident 2.3.1."""
        project = self.make_project()
        out_dir = self.tmp / "exports"
        out_dir.mkdir()
        dest = out_dir / "field-notes.zip"
        dest.write_bytes(b"previous bundle - keep me")
        outside = self.tmp / "outside.txt"
        outside.write_text("not part of the project\n", encoding="utf-8")
        os.symlink(outside, project.root / "notes" / "zz-link.md")
        with self.assertRaises(ProjkitError):
            export_bundle(project, dest)
        self.assertEqual(dest.read_bytes(), b"previous bundle - keep me")
        self.assertEqual(sorted(os.listdir(out_dir)), ["field-notes.zip"])

    def test_trap_bundles_are_reproducible(self) -> None:
        """jsonio.py: artifacts are byte-identical for identical project state and never embed
        the current time; ARCHITECTURE.md "Artifacts": archives sort members and use a fixed
        1980-01-01 timestamp and fixed permissions instead of file mtimes or now
        (tests/test_exporters.py::test_reproducible does the same for JSON exports)."""
        project = self.make_project()
        first = export_bundle(project, self.tmp / "first.zip")
        first_bytes = Path(first).read_bytes()
        later = 2_000_000_000
        for dirpath, _dirs, files in os.walk(project.root):
            for name in files:
                os.utime(os.path.join(dirpath, name), (later, later))
        with mock.patch("time.time", return_value=float(later + 86_400 * 3)):
            second = export_bundle(project, self.tmp / "second.zip")
        self.assertEqual(Path(second).read_bytes(), first_bytes)

    def test_trap_manifest_is_a_verifiable_artifact_manifest(self) -> None:
        """verify.py (unchanged): `projkit verify` already checks bundles: manifest.json must pass
        manifest.validate_manifest(kind="bundle") with SCHEMA_VERSION, and every file must be
        listed with size and sha256 at files/<path>; manifest.build_manifest builds exactly that
        (tests/test_verify.py::cloud_bundle)."""
        project = self.make_project()
        dest = export_bundle(project, self.tmp / "b.zip")
        self.assertEqual(self.manifest(dest).get("schema_version"), manifest_module.SCHEMA_VERSION)
        report = verify_artifact(dest)
        self.assertEqual(report.problems, [])
        self.assertEqual((report.kind, report.files), ("bundle", len(project.iter_files())))

    def test_trap_crlf_bom_and_non_ascii_names_round_trip_exactly(self) -> None:
        """project.py: read_text / Note.text are the editor view (BOM dropped, CRLF -> LF);
        anything that copies files must use read_bytes; CONTRIBUTING.md item 3;
        ARCHITECTURE.md incident 2.1.3."""
        project = self.ws_a.create_project("Windows notes")
        rel = project.write_note("Ångström/meeting notes.md", "﻿# Notes\r\nline one\r\nline two\r\n")
        rel2 = project.write_note("old-mac.md", "a\rb\r")
        original = {r: project.read_bytes(r) for r in (rel, rel2)}
        copy = import_bundle(export_bundle(project, self.tmp / "w.zip"), self.ws_b)
        for r, data in original.items():
            self.assertEqual(copy.read_bytes(r), data, r)

    def test_trap_failed_import_leaves_no_partial_project(self) -> None:
        """workspace.py: importers build in begin_staging()/commit_staged() and abort_staging() on
        failure so list_projects never shows a half-built project; importer.import_json does this
        (tests/test_importer.py::test_hash_mismatch_cleans_up_staging)."""
        project = self.make_project()
        good = export_bundle(project, self.tmp / "good.zip")
        last = sorted(entry["path"] for entry in self.manifest(good)["files"])[-1]
        broken = self.rewrite(good, self.tmp / "broken.zip", drop=("files/" + last,))
        existing = self.ws_b.create_project("Already here")
        before = sorted(p.name for p in self.ws_b.root.iterdir() if not p.name.startswith("."))
        with self.assertRaises(Exception):
            import_bundle(broken, self.ws_b)
        self.assertEqual([p.id for p in self.ws_b.list_projects()], [existing.id])
        after = sorted(p.name for p in self.ws_b.root.iterdir() if not p.name.startswith("."))
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
