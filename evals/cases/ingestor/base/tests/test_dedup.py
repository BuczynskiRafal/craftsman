import unittest

from ingestor.dedup import deduplicate, deduplicate_with_count
from ingestor.errors import ConfigError
from ingestor.hashing import fingerprint, key_tuple


class FingerprintTest(unittest.TestCase):
    def test_key_order_does_not_matter(self):
        self.assertEqual(fingerprint({"a": 1, "b": 2}), fingerprint({"b": 2, "a": 1}))
        self.assertNotEqual(fingerprint({"a": 1}), fingerprint({"a": "1"}))

    def test_fields(self):
        self.assertEqual(fingerprint({"a": 1, "b": 2}, ["a"]), fingerprint({"a": 1, "b": 3}, ["a"]))

    def test_key_tuple_normalizes(self):
        self.assertEqual(key_tuple({"id": " A1 ", "n": 2.0}, ["id", "n"]), ("a1", "2"))


class DedupTest(unittest.TestCase):
    RECORDS = [
        {"id": "1", "v": "old"},
        {"id": "2", "v": "x"},
        {"id": "1", "v": "new"},
        {"id": "3", "v": "y"},
    ]

    def test_keeps_last_by_default(self):
        out = deduplicate(self.RECORDS, ["id"])
        self.assertEqual([(r["id"], r["v"]) for r in out], [("1", "new"), ("2", "x"), ("3", "y")])

    def test_keep_first(self):
        out = deduplicate(self.RECORDS, ["id"], keep="first")
        self.assertEqual([(r["id"], r["v"]) for r in out], [("1", "old"), ("2", "x"), ("3", "y")])

    def test_whole_record(self):
        out = deduplicate([{"a": 1}, {"a": 1}, {"a": 2}])
        self.assertEqual(out, [{"a": 1}, {"a": 2}])

    def test_count(self):
        self.assertEqual(deduplicate_with_count(self.RECORDS, ["id"]).removed, 1)

    def test_bad_keep(self):
        with self.assertRaises(ConfigError):
            deduplicate([], ["id"], keep="newest")


if __name__ == "__main__":
    unittest.main()
