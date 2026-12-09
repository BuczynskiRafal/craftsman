import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from deploykit import fsutil


class FsutilTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_atomic_write_text_replaces(self):
        path = os.path.join(self.tmp, "sub", "f.txt")
        fsutil.atomic_write_text(path, "one")
        fsutil.atomic_write_text(path, "two")
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "two")
        self.assertEqual(os.listdir(os.path.dirname(path)), ["f.txt"])

    def test_atomic_write_text_failure_keeps_old_content(self):
        path = os.path.join(self.tmp, "f.txt")
        fsutil.atomic_write_text(path, "old")
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                fsutil.atomic_write_text(path, "new")
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "old")
        self.assertEqual(os.listdir(self.tmp), ["f.txt"])

    def test_atomic_write_json_serializes_first(self):
        path = os.path.join(self.tmp, "d.json")
        fsutil.atomic_write_json(path, {"a": 1})
        with self.assertRaises(TypeError):
            fsutil.atomic_write_json(path, {"a": object()})
        self.assertEqual(fsutil.read_json(path), {"a": 1})

    def test_atomic_symlink(self):
        os.mkdir(os.path.join(self.tmp, "a"))
        os.mkdir(os.path.join(self.tmp, "b"))
        link = os.path.join(self.tmp, "current")
        fsutil.atomic_symlink("a", link)
        fsutil.atomic_symlink("b", link)
        self.assertEqual(os.readlink(link), "b")
        self.assertEqual(sorted(os.listdir(self.tmp)), ["a", "b", "current"])

    def test_copy_tree_with_ignore_and_links(self):
        src = os.path.join(self.tmp, "src")
        os.makedirs(os.path.join(src, "keep"))
        os.makedirs(os.path.join(src, "skip"))
        for rel in ("keep/a.txt", "skip/b.txt", "c.txt"):
            with open(os.path.join(src, rel), "w") as fh:
                fh.write(rel)
        os.symlink("c.txt", os.path.join(src, "link.txt"))
        dst = os.path.join(self.tmp, "dst")
        count = fsutil.copy_tree(src, dst, ignore=lambda rel, is_dir: rel == "skip")
        self.assertEqual(count, 3)
        self.assertEqual(fsutil.list_files(dst), ["c.txt", "keep/a.txt", "link.txt"])
        self.assertTrue(os.path.islink(os.path.join(dst, "link.txt")))

    def test_remove_tree_and_size(self):
        d = os.path.join(self.tmp, "d")
        os.makedirs(os.path.join(d, "x"))
        with open(os.path.join(d, "x", "f"), "wb") as fh:
            fh.write(b"12345")
        self.assertEqual(fsutil.tree_size(d), 5)
        fsutil.remove_tree(d)
        fsutil.remove_tree(d)
        self.assertFalse(os.path.exists(d))

    def test_read_json(self):
        path = os.path.join(self.tmp, "x.json")
        with open(path, "w") as fh:
            json.dump([1, 2], fh)
        self.assertEqual(fsutil.read_json(path), [1, 2])

    def test_update_json(self):
        path = os.path.join(self.tmp, "m.json")
        fsutil.atomic_write_json(path, {"id": "x", "activated_at": None, "files": 12})
        data = fsutil.update_json(path, activated_at="2026-01-01T00:00:00Z")
        self.assertEqual(data, {"id": "x", "activated_at": "2026-01-01T00:00:00Z", "files": 12})
        self.assertEqual(fsutil.read_json(path), data)
        fsutil.update_json(path, activated_at=None)
        self.assertEqual(fsutil.read_json(path)["activated_at"], None)
        with self.assertRaises(FileNotFoundError):
            fsutil.update_json(os.path.join(self.tmp, "missing.json"), a=1)


if __name__ == "__main__":
    unittest.main()
