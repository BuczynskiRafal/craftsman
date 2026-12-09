from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from projkit import ManifestError
from projkit.atomic import atomic_write, atomic_writer
from projkit.jsonio import dump_bytes, dumps_canonical, dumps_compact, load_path, loads


class AtomicWriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_writes_and_replaces(self) -> None:
        target = self.tmp / "sub" / "f.bin"
        atomic_write(target, b"one")
        atomic_write(target, b"two")
        self.assertEqual(target.read_bytes(), b"two")
        self.assertEqual(sorted(p.name for p in target.parent.iterdir()), ["f.bin"])

    def test_failure_keeps_previous_file_and_leaves_no_temp(self) -> None:
        target = self.tmp / "f.bin"
        target.write_bytes(b"previous")
        with self.assertRaises(RuntimeError):
            with atomic_writer(target) as fh:
                fh.write(b"partial")
                raise RuntimeError("boom")
        self.assertEqual(target.read_bytes(), b"previous")
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["f.bin"])

    def test_failure_without_previous_file_creates_nothing(self) -> None:
        target = self.tmp / "new.bin"
        with self.assertRaises(RuntimeError):
            with atomic_writer(target) as fh:
                fh.write(b"partial")
                raise RuntimeError("boom")
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_rejects_text(self) -> None:
        with self.assertRaises(TypeError):
            atomic_write(self.tmp / "x", "text")  # type: ignore[arg-type]


class JsonIoTests(unittest.TestCase):
    def test_canonical_form(self) -> None:
        self.assertEqual(dumps_canonical({"b": 1, "a": "é"}), '{\n  "a": "é",\n  "b": 1\n}\n')
        self.assertEqual(dump_bytes({"a": "é"}), '{\n  "a": "é"\n}\n'.encode("utf-8"))

    def test_canonical_is_order_independent(self) -> None:
        self.assertEqual(dumps_canonical({"x": 1, "y": [1, 2]}), dumps_canonical({"y": [1, 2], "x": 1}))

    def test_compact(self) -> None:
        self.assertEqual(dumps_compact({"b": 1, "a": 2}), '{"a":2,"b":1}')

    def test_loads_errors_are_manifest_errors(self) -> None:
        with self.assertRaises(ManifestError):
            loads(b"{nope")
        with self.assertRaises(ManifestError):
            loads(b"\xff\xfe")

    def test_load_path_missing(self) -> None:
        with self.assertRaises(ManifestError):
            load_path("/nonexistent/definitely/not/here.json")


if __name__ == "__main__":
    unittest.main()
