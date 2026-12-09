import unittest

from ingestor import record as rec


class RecordHelpersTest(unittest.TestCase):
    def test_is_missing_only_for_none(self):
        self.assertTrue(rec.is_missing(None))
        for value in ("", 0, 0.0, False, [], {}):
            self.assertFalse(rec.is_missing(value), value)

    def test_get_path_nested(self):
        record = {"a": {"b": {"c": 1}}, "x": 2}
        self.assertEqual(rec.get_path(record, "a.b.c"), 1)
        self.assertEqual(rec.get_path(record, "x"), 2)
        self.assertIsNone(rec.get_path(record, "a.z"))
        self.assertEqual(rec.get_path(record, "x.y", "d"), "d")

    def test_has_path_distinguishes_none(self):
        record = {"a": None}
        self.assertTrue(rec.has_path(record, "a"))
        self.assertFalse(rec.has_path(record, "b"))

    def test_set_path_creates_parents(self):
        record = {}
        rec.set_path(record, "a.b", 3)
        self.assertEqual(record, {"a": {"b": 3}})
        rec.set_path(record, "a.c", 4)
        self.assertEqual(record, {"a": {"b": 3, "c": 4}})

    def test_delete_path(self):
        record = {"a": {"b": 1, "c": 2}}
        self.assertTrue(rec.delete_path(record, "a.b"))
        self.assertFalse(rec.delete_path(record, "a.b"))
        self.assertFalse(rec.delete_path(record, "z.q"))
        self.assertEqual(record, {"a": {"c": 2}})

    def test_copy_record_is_deep_for_dicts_and_lists(self):
        original = {"a": {"b": 1}, "l": [{"x": 1}, 2]}
        copy = rec.copy_record(original)
        copy["a"]["b"] = 9
        copy["l"][0]["x"] = 9
        self.assertEqual(original, {"a": {"b": 1}, "l": [{"x": 1}, 2]})

    def test_project_keeps_order(self):
        self.assertEqual(list(rec.project({"a": 1, "b": 2, "c": 3}, ["c", "a"])), ["c", "a"])

    def test_normalize_key(self):
        self.assertEqual(rec.normalize_key("  ABC "), "abc")
        self.assertEqual(rec.normalize_key(7.0), "7")
        self.assertEqual(rec.normalize_key(7), "7")
        self.assertIsNone(rec.normalize_key(None))

    def test_field_names_in_order_of_appearance(self):
        self.assertEqual(rec.field_names([{"a": 1}, {"b": 2, "a": 3}, {"c": 1}]), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
