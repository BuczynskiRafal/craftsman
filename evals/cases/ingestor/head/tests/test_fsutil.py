import os

from ingestor.fsutil import atomic_write_text, atomic_writer, ensure_parent, unique_path

from .helpers import TempDirTestCase


class FsutilTest(TempDirTestCase):
    def test_atomic_write_text(self):
        path = self.tmp / "a" / "b.txt"
        atomic_write_text(path, "hello")
        self.assertEqual(path.read_text(encoding="utf-8"), "hello")

    def test_failure_keeps_old_content(self):
        path = self.write_text("x.txt", "old")
        with self.assertRaises(ValueError):
            with atomic_writer(path) as handle:
                handle.write("new")
                raise ValueError("stop")
        self.assertEqual(path.read_text(encoding="utf-8"), "old")
        self.assertEqual(sorted(os.listdir(self.tmp)), ["x.txt"])

    def test_ensure_parent(self):
        path = ensure_parent(self.tmp / "d" / "e" / "f.txt")
        self.assertTrue(path.parent.is_dir())

    def test_unique_path(self):
        self.write_text("a.csv", "")
        self.write_text("a-1.csv", "")
        self.assertEqual(unique_path(self.tmp, "a.csv").name, "a-2.csv")
        self.assertEqual(unique_path(self.tmp, "b.csv").name, "b.csv")
