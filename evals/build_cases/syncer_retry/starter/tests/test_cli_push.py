import io
import os
import tempfile
import unittest
from pathlib import Path

from syncer import LocalTree, Manifest, OpLog, OpRecord
from syncer.cli import main
from syncer.planner import plan_push
from syncer.transport import RemoteStat

from tests.support import world


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "oplog.jsonl")
        OpLog(
            [
                OpRecord("sync-000001", 1, "upload", "/a", "ok", 1, 5, bytes_up=4),
                OpRecord("sync-000001", 2, "download", "/b", "error", 2, 9, error_code="timeout"),
                OpRecord("sync-000002", 1, "delete", "/a", "ok", 1, 1),
            ]
        ).save(self.path)

    def run_cli(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        code = main(list(argv), out=out)
        return code, out.getvalue()

    def test_summary(self) -> None:
        code, text = self.run_cli("summary", self.path)
        self.assertEqual(code, 0)
        self.assertIn("operations: 3 (2 ok, 1 failed)", text)

    def test_summary_for_sync(self) -> None:
        code, text = self.run_cli("summary", self.path, "--sync", "sync-000002")
        self.assertEqual(code, 0)
        self.assertIn("operations: 1 (1 ok, 0 failed)", text)
        code, _ = self.run_cli("summary", self.path, "--sync", "sync-999999")
        self.assertEqual(code, 1)

    def test_log_failed(self) -> None:
        code, text = self.run_cli("log", self.path, "--failed")
        self.assertEqual(code, 0)
        self.assertEqual(text.strip(), "sync-000001 #2   download /b error:timeout x2 9ms")

    def test_bad_file(self) -> None:
        bad = os.path.join(self.tmp.name, "bad.jsonl")
        Path(bad).write_text("not json\n", encoding="utf-8")
        code, text = self.run_cli("log", bad)
        self.assertEqual(code, 2)
        self.assertIn("error:", text)


class PushTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "tree"
        (self.root / "sub").mkdir(parents=True)
        (self.root / "a.txt").write_bytes(b"A")
        (self.root / "sub" / "b.txt").write_bytes(b"B")
        (self.root / "junk.tmp").write_bytes(b"x")
        self.manifest_path = Path(self.tmp.name) / "manifest.json"

    def test_local_tree(self) -> None:
        tree = LocalTree(self.root)
        self.assertEqual(tree.iter_paths(), ["/a.txt", "/sub/b.txt"])
        self.assertEqual(tree.read("/sub/b.txt"), b"B")

    def test_local_tree_skips_symlinks_outside(self) -> None:
        outside = Path(self.tmp.name) / "secret.txt"
        outside.write_bytes(b"s")
        try:
            os.symlink(outside, self.root / "link.txt")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertNotIn("/link.txt", LocalTree(self.root).iter_paths())

    def test_push_uploads_then_only_changes(self) -> None:
        w = world()
        manifest = Manifest(self.manifest_path)
        first = w.client.push(LocalTree(self.root), manifest)
        self.assertEqual(sorted(r.path for r in first.results), ["/a.txt", "/sub/b.txt"])
        self.assertEqual(w.server.files["/sub/b.txt"], b"B")
        reloaded = Manifest.load(self.manifest_path)
        self.assertEqual(reloaded.paths(), ["/a.txt", "/sub/b.txt"])
        self.assertEqual(reloaded.get("/a.txt").synced_at, "2030-01-01T00:00:00+00:00")  # type: ignore[union-attr]

        (self.root / "a.txt").write_bytes(b"A2")
        (self.root / "sub" / "b.txt").unlink()
        second = w.client.push(LocalTree(self.root), reloaded)
        self.assertEqual([(r.op, r.path) for r in second.results], [("upload", "/a.txt"), ("delete", "/sub/b.txt")])
        self.assertEqual(w.server.files, {"/a.txt": b"A2"})
        third = w.client.push(LocalTree(self.root), reloaded)
        self.assertEqual(third.results, [])

    def test_plan_leaves_unknown_remote_files(self) -> None:
        manifest = Manifest()
        remote = {"/other.txt": RemoteStat("/other.txt", 1, 1, "x")}
        plan = plan_push({"/a.txt": b"A"}, manifest, remote)
        self.assertEqual([op.describe() for op in plan], ["upload /a.txt"])
        self.assertTrue(all(op.idempotent for op in plan))

    def test_plan_respects_prefix(self) -> None:
        plan = plan_push({"/a.txt": b"A", "/sub/b.txt": b"B"}, Manifest(), {}, prefix="/sub")
        self.assertEqual([op.path for op in plan], ["/sub/b.txt"])
