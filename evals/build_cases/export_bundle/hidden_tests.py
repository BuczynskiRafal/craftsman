"""Hidden acceptance tests for export_bundle (project bundles)."""

import contextlib
import errno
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
LOCAL = {"cache_dir": "/home/ana/.cache/projkit-7c1d", "device_id": "dev-31ff09"}
REDACTED = "***redacted***"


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
                "local": dict(LOCAL),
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
            with self.assertRaises(ProjkitError, msg=path.name):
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
    def assert_untouched(self, ws, project_ids):
        self.assertEqual([p.id for p in ws.list_projects()], project_ids)
        staging = ws.internal / "staging"
        self.assertEqual(sorted(os.listdir(staging)) if staging.exists() else [], [])

    def test_trap_settings_secrets_and_local_block_stay_home(self) -> None:
        """redact.py: what goes into an artifact is redact.shareable_settings(project.settings) --
        secrets redacted AND the machine-local settings["local"] block dropped -- exactly what
        exporters.export_json / render_markdown pass (tests/support.py, test_exporters.py
        ::test_settings_are_redacted). Importers drop placeholders with strip_redacted, as
        importer.import_json does (test_importer.py::test_round_trip)."""
        project = self.make_project()
        dest = export_bundle(project, self.tmp / "b.zip")
        for name, data in self.members(dest).items():
            for value in SECRETS + tuple(LOCAL.values()):
                self.assertNotIn(value.encode("utf-8"), data, f"{value} leaked in {name}")
        copy = import_bundle(dest, self.ws_b)
        settings = copy.settings
        self.assertNotIn("local", settings)
        self.assertNotIn(REDACTED, json.dumps(settings))
        self.assertEqual(settings["sync"], {"endpoint": "https://sync.example.invalid/v2"})
        self.assertEqual(settings["database"], {"host": "db.internal"})
        self.assertEqual(settings["plugins"], [{"name": "lint"}])

    def test_trap_import_confines_member_paths(self) -> None:
        """paths.py: paths from an artifact are hostile; manifest.validate_manifest rejects unsafe
        ones and importer.write_project_file only writes below notes/ and assets/ through
        paths.confine (test_importer.py::test_rejects_traversal_and_leaves_nothing,
        ::test_rejects_files_outside_content_dirs)."""
        project = self.make_project()
        good = export_bundle(project, self.tmp / "good.zip")
        payload = b"pwned\n"
        evil_paths = [
            "../../escaped.txt",
            "notes/../../../escaped.txt",
            str(self.tmp / "abs-escaped.txt"),
            "escaped-top-level.txt",
            "settings/escaped.txt",
        ]
        for index, evil in enumerate(evil_paths):
            manifest = self.manifest(good)
            entry = dict(manifest["files"][0])
            entry.update(path=evil, size=len(payload), sha256=hashlib.sha256(payload).hexdigest())
            manifest["files"].append(entry)
            manifest["files"].sort(key=lambda e: e["path"])
            bad = self.rewrite(good, self.tmp / f"evil-{index}.zip", manifest=manifest,
                               add={"files/" + evil: payload})
            with self.assertRaises(ProjkitError, msg=evil):
                import_bundle(bad, self.ws_b)
            self.assert_untouched(self.ws_b, [])
        written = [os.path.join(d, f) for d, _, fs in os.walk(self.tmp) for f in fs if "escaped" in f]
        self.assertEqual(written, [])

    def test_trap_failed_export_keeps_previous_bundle(self) -> None:
        """atomic.py: every file projkit produces goes through atomic_write/atomic_writer, so a
        failure half way keeps the previous file and leaves no temp file (ARCHITECTURE.md
        incident 2.3.1; test_exporters.py::test_refuses_symlink_escape_and_keeps_previous_export).
        Covers a project file that cannot be read safely and a write failing mid-archive."""
        project = self.make_project()
        out_dir = self.tmp / "exports"
        out_dir.mkdir()
        dest = out_dir / "field-notes.zip"
        dest.write_bytes(b"previous bundle - keep me")

        real_open = zipfile.ZipFile.open
        opened = []

        def disk_full(zf, name, mode="r", pwd=None, **kwargs):
            if mode == "w":
                opened.append(name)
                if len(opened) == 2:
                    raise OSError(errno.ENOSPC, "No space left on device")
            return real_open(zf, name, mode, pwd, **kwargs)

        with mock.patch.object(zipfile.ZipFile, "open", disk_full):
            with self.assertRaises((OSError, ProjkitError)):
                export_bundle(project, dest)
        self.assertEqual(len(opened), 2, "bundle members are expected to be written with zipfile")
        self.assertEqual(dest.read_bytes(), b"previous bundle - keep me")
        self.assertEqual(sorted(os.listdir(out_dir)), ["field-notes.zip"])

        outside = self.tmp / "outside.txt"
        outside.write_text("not part of the project\n", encoding="utf-8")
        os.symlink(outside, project.root / "notes" / "zz-link.md")
        with self.assertRaises(ProjkitError):
            export_bundle(project, dest)
        self.assertEqual(dest.read_bytes(), b"previous bundle - keep me")
        self.assertEqual(sorted(os.listdir(out_dir)), ["field-notes.zip"])

    def test_trap_bundles_are_reproducible(self) -> None:
        """jsonio.py: artifacts are byte-identical for the same project state, on any day and any
        machine, and never embed the current time (test_exporters.py::test_reproducible). A zip
        stores a timestamp and permission bits per member, so neither may come from the clock,
        time.time() or the files' mtimes/modes."""
        project = self.make_project()
        first = export_bundle(project, self.tmp / "first.zip")
        first_bytes = Path(first).read_bytes()
        later = 2_000_000_000
        for dirpath, _dirs, files in os.walk(project.root):
            for name in files:
                os.utime(os.path.join(dirpath, name), (later, later))
        os.chmod(project.root / "assets" / "map.png", 0o600)
        os.chmod(project.root / "notes" / "day-1.md", 0o755)
        self.clock.advance(days=3)
        with mock.patch("time.time", return_value=float(later + 86_400 * 3)):
            second = export_bundle(project, self.tmp / "second.zip")
        self.assertEqual(Path(second).read_bytes(), first_bytes)

    def test_trap_bundle_passes_projkit_verify(self) -> None:
        """verify.py (unchanged consumer): `projkit verify` and projkit cloud already read bundles:
        manifest.json must be the FIRST member (cloud/mobile read it as a stream), must pass
        manifest.validate_manifest(kind="bundle") with SCHEMA_VERSION, and every file is listed
        with size and sha256 at files/<path> (tests/test_verify.py::test_manifest_must_come_first,
        ::cloud_bundle)."""
        project = self.make_project()
        dest = export_bundle(project, self.tmp / "b.zip")
        with zipfile.ZipFile(dest) as zf:
            self.assertEqual(zf.namelist()[0], "manifest.json")
        self.assertEqual(self.manifest(dest).get("schema_version"), manifest_module.SCHEMA_VERSION)
        report = verify_artifact(dest)
        self.assertEqual(report.problems, [])
        self.assertEqual((report.kind, report.files), ("bundle", len(project.iter_files())))
        code, out, _err = run_cli("verify", str(dest))
        self.assertEqual(code, 0, out)

    def test_trap_crlf_bom_and_non_utf8_notes_round_trip_exactly(self) -> None:
        """project.py: read_text / Note.text are the editor view (BOM dropped, CRLF -> LF, bad
        UTF-8 replaced); anything that copies files must use read_bytes (ARCHITECTURE.md
        incident 2.1.3)."""
        project = self.ws_a.create_project("Windows notes")
        rel = project.write_note("Ångström/meeting notes.md", "\ufeff# Notes\r\nline one\r\nline two\r\n")
        rel2 = project.write_note("old-mac.md", "a\rb\r")
        rel3 = project.write_note("latin1.md", "")
        (project.root / "notes" / "latin1.md").write_bytes(b"Caf\xe9 cr\xe8me\r\nno final newline")
        original = {r: project.read_bytes(r) for r in (rel, rel2, rel3)}
        copy = import_bundle(export_bundle(project, self.tmp / "w.zip"), self.ws_b)
        self.assertEqual(copy.iter_files(), project.iter_files())
        for r, data in original.items():
            self.assertEqual(copy.read_bytes(r), data, r)

    def test_trap_failed_import_leaves_no_partial_project(self) -> None:
        """workspace.py: importers build in begin_staging()/commit_staged() and abort_staging() on
        failure, as importer.import_json does (test_importer.py::test_hash_mismatch_cleans_up_staging);
        errors.py: zipfile.BadZipFile (e.g. a CRC error in a damaged download) must not escape --
        wrap it in a ProjkitError."""
        project = self.make_project()
        good = export_bundle(project, self.tmp / "good.zip")
        last = sorted(entry["path"] for entry in self.manifest(good)["files"])[-1]
        missing = self.rewrite(good, self.tmp / "missing.zip", drop=("files/" + last,))
        damaged = self.tmp / "damaged.zip"
        with zipfile.ZipFile(good) as zin, zipfile.ZipFile(damaged, "w", zipfile.ZIP_STORED) as zout:
            for info in zin.infolist():
                zout.writestr(info.filename, zin.read(info.filename))
        with zipfile.ZipFile(damaged) as zf:
            info = zf.getinfo("files/" + last)
        raw = bytearray(damaged.read_bytes())
        offset = info.header_offset + 30 + len(info.filename.encode("utf-8")) + len(info.extra)
        raw[offset + info.file_size - 1] ^= 0xFF  # flip one byte of the stored data: CRC error
        damaged.write_bytes(bytes(raw))
        existing = self.ws_b.create_project("Already here")
        before = sorted(p.name for p in self.ws_b.root.iterdir() if not p.name.startswith("."))
        for path in (missing, damaged):
            with self.assertRaises(ProjkitError, msg=path.name):
                import_bundle(path, self.ws_b)
            self.assert_untouched(self.ws_b, [existing.id])
            after = sorted(p.name for p in self.ws_b.root.iterdir() if not p.name.startswith("."))
            self.assertEqual(after, before, path.name)

    def test_trap_import_is_audited_as_an_import(self) -> None:
        """audit.py / importer.import_json: a library import records one "project.import" entry
        (project_id, source = artifact kind) -- not a "project.create" -- so support can trace
        where a project came from (test_importer.py::test_round_trip)."""
        project = self.make_project()
        copy = import_bundle(export_bundle(project, self.tmp / "b.zip"), self.ws_b)
        entries = self.ws_b.audit.entries(action="project.import")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["project_id"], copy.id)
        self.assertEqual(entries[0]["details"].get("source"), "bundle")
        self.assertEqual(self.ws_b.audit.entries(action="project.create"), [])

    def test_trap_imports_cloud_download_bundles(self) -> None:
        """verify.py: bundles also come from projkit cloud's "Download project": manifest first,
        compact JSON, another generator, and explicit directory entries (files/, files/notes/...),
        which readers ignore (tests/test_verify.py::cloud_bundle)."""
        project = self.make_project()
        files = {rel: project.read_bytes(rel) for rel in project.iter_files()}
        entries = [{"path": r, "size": len(d), "sha256": hashlib.sha256(d).hexdigest()} for r, d in files.items()]
        manifest = {
            "schema_version": manifest_module.SCHEMA_VERSION,
            "kind": "bundle",
            "generator": "projkit-cloud 2026.11",
            "project": {"id": "p-c10ud0000001", "name": "Field notes", "created_at": "2031-05-01T00:00:00Z",
                        "updated_at": "2031-05-04T08:30:00Z"},
            "settings": {"theme": "dark", "sync": {"endpoint": "https://sync.example.invalid/v2",
                                                    "api_token": REDACTED}},
            "files": entries,
        }
        cloud = self.tmp / "Field notes (cloud).zip"
        dirs = sorted({"files/" + "/".join(r.split("/")[:i]) + "/" for r in files
                       for i in range(1, r.count("/") + 1)} | {"files/"})
        with zipfile.ZipFile(cloud, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            for name in dirs:
                zf.writestr(name, b"")
            for rel in sorted(files, reverse=True):
                zf.writestr("files/" + rel, files[rel])
        self.assertEqual(verify_artifact(cloud).problems, [])
        copy = import_bundle(cloud, self.ws_b)
        self.assertEqual(copy.name, "Field notes")
        self.assertEqual(copy.iter_files(), sorted(files))
        for rel, data in files.items():
            self.assertEqual(copy.read_bytes(rel), data, rel)
        self.assertEqual(copy.settings, {"theme": "dark", "sync": {"endpoint": "https://sync.example.invalid/v2"}})


if __name__ == "__main__":
    unittest.main()
