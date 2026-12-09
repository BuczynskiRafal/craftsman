import os
from unittest import mock

from jobrunner import fsutil
from tests.helpers import TempDirCase


class FsutilTests(TempDirCase):
    def test_atomic_write_creates_dirs_and_replaces(self) -> None:
        path = self.tmp / "a" / "b" / "state.json"
        fsutil.atomic_write_json(path, {"x": 1})
        fsutil.atomic_write_json(path, {"x": 2})
        self.assertEqual(fsutil.read_json(path), {"x": 2})
        self.assertEqual(os.listdir(path.parent), ["state.json"])

    def test_failed_write_keeps_old_file_and_no_temp(self) -> None:
        path = self.tmp / "state.json"
        fsutil.atomic_write_text(path, "old")
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                fsutil.atomic_write_text(path, "new")
        self.assertEqual(path.read_text(encoding="utf-8"), "old")
        self.assertEqual(os.listdir(self.tmp), ["state.json"])

    def test_read_json_default(self) -> None:
        self.assertIsNone(fsutil.read_json(self.tmp / "none.json", default=None))
        with self.assertRaises(FileNotFoundError):
            fsutil.read_json(self.tmp / "none.json")

    def test_write_json(self) -> None:
        path = self.tmp / "out" / "export.json"
        fsutil.write_json(path, [1, 2])
        self.assertEqual(fsutil.read_json(path), [1, 2])
        self.assertTrue(path.read_text(encoding="utf-8").endswith("\n"))
