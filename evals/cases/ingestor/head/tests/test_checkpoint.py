from ingestor.checkpoint import (
    Checkpoint,
    check_matches,
    clear_checkpoint,
    load_checkpoint,
    restore_size,
    save_checkpoint,
)
from ingestor.errors import ConfigError

from .helpers import TempDirTestCase


class CheckpointTest(TempDirTestCase):
    def test_round_trip(self):
        path = self.tmp / "c.json"
        save_checkpoint(path, Checkpoint("in.csv", offset=10, written=8, rejected=2, output_bytes=90, rejects_bytes=31))
        self.assertEqual(load_checkpoint(path), Checkpoint("in.csv", 10, 8, 2, 90, 31))

    def test_absent(self):
        self.assertIsNone(load_checkpoint(self.tmp / "none.json"))

    def test_clear(self):
        path = self.tmp / "c.json"
        save_checkpoint(path, Checkpoint("in.csv", 1, 1))
        clear_checkpoint(path)
        self.assertFalse(path.exists())
        clear_checkpoint(path)

    def test_corrupt_files_raise(self):
        cases = {
            "a.json": "{",
            "b.json": '{"version": 2, "input_path": "x", "offset": 1, "written": 1, "output_bytes": 9}',
            "c.json": '{"version": 1, "input_path": "x", "offset": "many", "written": 1, "output_bytes": 9}',
            "d.json": '{"version": 1, "input_path": "x", "written": 1, "output_bytes": 9}',
            "e.json": '{"version": 1, "input_path": "x", "offset": -1, "written": 1, "output_bytes": 9}',
            "f.json": '{"version": 1, "input_path": "x", "offset": 1, "written": 1}',
        }
        for name, text in cases.items():
            with self.subTest(name=name), self.assertRaises(ConfigError):
                load_checkpoint(self.write_text(name, text))

    def test_check_matches(self):
        check_matches(Checkpoint(str(self.tmp / "in.csv"), 0, 0), self.tmp / "in.csv")
        with self.assertRaises(ConfigError):
            check_matches(Checkpoint("other.csv", 0, 0), self.tmp / "in.csv")

    def test_restore_size(self):
        path = self.write_text("out.jsonl", '{"id": 1}\n{"id": 2}\n{"id"')
        restore_size(path, 10)
        self.assertEqual(path.read_text(), '{"id": 1}\n')
        restore_size(path, 10)
        self.assertEqual(path.read_text(), '{"id": 1}\n')
        restore_size(self.tmp / "absent.jsonl", 0)
        with self.assertRaises(ConfigError):
            restore_size(path, 11)
