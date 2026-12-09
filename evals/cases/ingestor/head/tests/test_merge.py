import unittest

from ingestor.errors import ConfigError
from ingestor.merge import apply_delta, merge_files

from .helpers import TempDirTestCase


class ApplyDeltaTest(unittest.TestCase):
    def test_new_keys_are_appended(self):
        snapshot = [{"id": "1", "v": "a"}, {"id": "2", "v": "b"}]
        delta = [{"id": "3", "v": "c"}]
        self.assertEqual([r["id"] for r in apply_delta(snapshot, delta, ["id"])], ["1", "2", "3"])

    def test_tombstone_of_unknown_key_is_ignored(self):
        out = apply_delta([{"id": "1"}], [{"id": "9", "_deleted": "true"}], ["id"])
        self.assertEqual(out, [{"id": "1"}])

    def test_tombstone_field_is_removed_from_output(self):
        out = apply_delta([], [{"id": "1", "_deleted": "false"}], ["id"])
        self.assertEqual(out, [{"id": "1"}])

    def test_needs_keys(self):
        with self.assertRaises(ConfigError):
            apply_delta([], [], [])


class MergeFilesTest(TempDirTestCase):
    def test_merge_csv(self):
        snapshot = self.write_csv("snap.csv", ["id", "name"], [["1", "Ann"], ["2", "Bo"]])
        delta = self.write_csv("delta.csv", ["id", "name"], [["3", "Cy"]])
        out = self.tmp / "merged.csv"
        self.assertEqual(merge_files(snapshot, delta, out, ["id"]), 3)
        self.assertEqual([r["name"] for r in self.read_csv(out)], ["Ann", "Bo", "Cy"])


if __name__ == "__main__":
    unittest.main()
