import unittest

from ingestor.profile import profile_file, profile_records

from .helpers import TempDirTestCase


class ProfileRecordsTest(unittest.TestCase):
    def test_counts_and_types(self):
        profile = profile_records([
            {"id": "1", "price": "2.5", "flag": "yes"},
            {"id": "2", "price": "", "flag": "no"},
            {"id": "3", "price": "4", "note": "x"},
        ])
        data = {c["name"]: c for c in profile.to_dict()["columns"]}
        self.assertEqual(profile.records, 3)
        self.assertEqual(data["id"]["type"], "int")
        self.assertEqual(data["price"]["type"], "float")
        self.assertEqual(data["price"]["empty"], 1)
        self.assertEqual(data["flag"]["type"], "bool")
        self.assertEqual(data["flag"]["missing"], 1)
        self.assertEqual(data["note"]["missing"], 2)
        self.assertEqual(data["note"]["type"], "str")

    def test_top_values(self):
        profile = profile_records([{"c": "a"}, {"c": "b"}, {"c": "a"}])
        self.assertEqual(profile.to_dict()["columns"][0]["top"][0], ["a", 2])

    def test_empty(self):
        self.assertEqual(profile_records([]).to_dict(), {"records": 0, "columns": []})


class ProfileFileTest(TempDirTestCase):
    def test_profile_file(self):
        path = self.write_jsonl("a.jsonl", [{"a": 1}, {"a": 2, "b": None}])
        profile = profile_file(path)
        self.assertEqual(profile.records, 2)
        self.assertIn("2 records, 2 columns", profile.format_text())


if __name__ == "__main__":
    unittest.main()
