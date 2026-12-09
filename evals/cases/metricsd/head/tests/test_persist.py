import json
import os
import unittest
from unittest import mock

from metricsd import persist
from metricsd.errors import StoreError
from tests.helpers import SECOND, T0, TempDirTestCase, key, make_store

CPU_A = key("cpu", host="a")


class PersistTests(TempDirTestCase):
    def test_round_trip(self) -> None:
        store = make_store({CPU_A: [(T0, 0.5), (T0 + 15 * SECOND, 0.75)], key("up"): [(T0, 1.0)]})
        path = self.path("data.json")
        persist.save(store, path, saved_at=T0 + 20 * SECOND)
        loaded = persist.load(path)
        self.assertEqual(loaded.dump(), store.dump())
        doc = json.loads(self.read("data.json"))
        self.assertEqual(doc["version"], 2)
        self.assertEqual(doc["saved_at"], T0 + 20 * SECOND)
        self.assertEqual(doc["series"][0]["points"][1], [T0 + 15 * SECOND, 0.75])

    def test_version_1_files_hold_seconds(self) -> None:
        v1 = {"version": 1, "saved_at": 1699999220.0,
              "series": [{"name": "cpu", "labels": {"host": "a"}, "points": [[1699999200.0, 0.5], [1699999215.25, 0.75]]}]}
        loaded = persist.load(self.write("v1.json", json.dumps(v1)))
        self.assertEqual(loaded.range(CPU_A), [(T0, 0.5), (T0 + 15_250, 0.75)])
        path = self.path("v1.json")
        persist.save(loaded, path)
        self.assertEqual(json.loads(self.read("v1.json"))["version"], 2)
        self.assertEqual(persist.load(path).dump(), loaded.dump())

    def test_missing_file_is_empty(self) -> None:
        self.assertEqual(len(persist.load(self.path("nope.json"))), 0)

    def test_bad_files(self) -> None:
        self.write("bad.json", "{not json")
        with self.assertRaises(StoreError):
            persist.load(self.path("bad.json"))
        self.write("v9.json", json.dumps({"version": 9, "series": []}))
        with self.assertRaises(StoreError):
            persist.load(self.path("v9.json"))
        self.write("entry.json", json.dumps({"version": 2, "series": [{"labels": {}}]}))
        with self.assertRaises(StoreError):
            persist.load(self.path("entry.json"))
        self.write("entry.json", json.dumps({"version": 1, "series": [{"name": "a", "points": [["x", 1]]}]}))
        with self.assertRaises(StoreError):
            persist.load(self.path("entry.json"))

    def test_failed_write_keeps_old_file_and_no_temp_files(self) -> None:
        path = self.path("data.json")
        persist.save(make_store({CPU_A: [(T0, 1.0)]}), path)
        with mock.patch("metricsd.persist.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(StoreError):
                persist.save(make_store({CPU_A: [(T0, 2.0)]}), path)
        self.assertEqual(persist.load(path).range(CPU_A), [(T0, 1.0)])
        self.assertEqual(os.listdir(self.dir), ["data.json"])

    def test_describe(self) -> None:
        store = make_store({CPU_A: [(T0, 1.0), (T0 + SECOND, 2.0)]})
        self.assertEqual(persist.describe(store), 'cpu{host="a"} 2 points')


if __name__ == "__main__":
    unittest.main()
