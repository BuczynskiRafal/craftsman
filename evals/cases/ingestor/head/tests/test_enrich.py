import unittest

from ingestor.enrich import Enricher
from ingestor.errors import ConfigError, LookupMissError
from ingestor.lookup import LookupTable

from .helpers import FakeClock, TempDirTestCase


class LookupTableTest(TempDirTestCase):
    def test_load_and_get(self):
        path = self.write_csv("c.csv", ["id", "name"], [["A1", "Ann"], ["b2", "Bo"], ["a1", "Ann 2"]])
        table = LookupTable(path, "id")
        self.assertEqual(len(table), 2)
        self.assertEqual(table.get(" a1"), {"id": "a1", "name": "Ann 2"})
        self.assertIn("B2", table)
        self.assertIsNone(table.get("zz"))
        self.assertEqual(table.version, 1)

    def test_get_returns_copy(self):
        table = LookupTable(self.write_csv("c.csv", ["id", "name"], [["1", "Ann"]]), "id")
        table.get("1")["name"] = "changed"
        self.assertEqual(table.get("1")["name"], "Ann")

    def test_missing_key_column(self):
        with self.assertRaises(ConfigError):
            LookupTable(self.write_csv("c.csv", ["code"], [["1"]]), "id")

    def test_reload_if_changed(self):
        path = self.write_csv("c.csv", ["id", "name"], [["1", "Ann"]])
        table = LookupTable(path, "id")
        self.assertFalse(table.reload_if_changed())
        self.write_csv("c.csv", ["id", "name"], [["1", "Ann"], ["2", "Bo"]])
        self.assertTrue(table.changed())
        self.assertTrue(table.reload_if_changed())
        self.assertEqual(table.get("2")["name"], "Bo")
        self.assertFalse(table.reload_if_changed())

    def test_missing_file_is_not_a_change(self):
        path = self.write_csv("c.csv", ["id", "name"], [["1", "Ann"]])
        table = LookupTable(path, "id")
        path.unlink()
        self.assertFalse(table.reload_if_changed())
        self.assertEqual(table.get("1")["name"], "Ann")

    def test_refresh(self):
        clock = FakeClock()
        table = LookupTable(self.write_csv("c.csv", ["id", "tier"], [["1", "gold"]]), "id",
                            refresh_seconds=60, clock=clock)
        self.write_csv("c.csv", ["id", "tier"], [["1", "gold"], ["3", "pro"]])
        clock.advance(30)
        self.assertIsNone(table.get("3"))
        clock.advance(31)
        self.assertEqual(table.get("3")["tier"], "pro")
        self.assertEqual(table.reloads, 1)

    def test_no_refresh_by_default(self):
        table = LookupTable(self.write_csv("c.csv", ["id", "tier"], [["2", "free"]]), "id")
        self.write_csv("c.csv", ["id", "tier"], [["2", "pro"]])
        self.assertEqual(table.get("2")["tier"], "free")
        self.assertEqual(table.reloads, 0)

    def test_reload_reads_new_content(self):
        path = self.write_csv("c.csv", ["id", "name"], [["1", "Ann"]])
        table = LookupTable(path, "id")
        self.write_csv("c.csv", ["id", "name"], [["1", "Anna"]])
        table.reload()
        self.assertEqual(table.get("1")["name"], "Anna")
        self.assertEqual(table.version, 2)


class EnricherTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.path = self.write_csv("c.csv", ["id", "name", "tier"], [["1", "Ann", "gold"], ["2", "Bo", "free"]])
        self.table = LookupTable(self.path, "id")

    def test_adds_prefixed_fields(self):
        enricher = Enricher(self.table, "customer", prefix="c_")
        out = enricher.enrich({"customer": 1, "total": 5})
        self.assertEqual(out, {"customer": 1, "total": 5, "c_name": "Ann", "c_tier": "gold"})
        self.assertEqual(enricher.stats.enriched, 1)

    def test_selected_fields(self):
        enricher = Enricher(self.table, "customer", fields=["tier"])
        self.assertEqual(enricher.enrich({"customer": "2"}), {"customer": "2", "tier": "free"})

    def test_unknown_field(self):
        with self.assertRaises(ConfigError):
            Enricher(self.table, "customer", fields=["email"])

    def test_on_missing(self):
        record = {"customer": "9"}
        self.assertEqual(Enricher(self.table, "customer").enrich(record), record)
        self.assertEqual(Enricher(self.table, "customer", fields=["tier"], on_missing="null").enrich(record),
                         {"customer": "9", "tier": None})
        self.assertIsNone(Enricher(self.table, "customer", on_missing="drop").enrich(record))
        with self.assertRaises(LookupMissError):
            Enricher(self.table, "customer", on_missing="fail").enrich(record)
        with self.assertRaises(ConfigError):
            Enricher(self.table, "customer", on_missing="ignore")

    def test_enrich_all_drops(self):
        enricher = Enricher(self.table, "customer", on_missing="drop")
        out = enricher.enrich_all([{"customer": "1"}, {"customer": "9"}, {"customer": "2"}])
        self.assertEqual([r["name"] for r in out], ["Ann", "Bo"])
        self.assertEqual((enricher.stats.missing, enricher.stats.dropped), (1, 1))
        self.assertEqual(enricher.stats.missing_keys, ["9"])

    def test_stream_is_lazy(self):
        enricher = Enricher(self.table, "customer", fields=["tier"])
        stream = enricher.stream(iter([{"customer": "1"}, {"customer": "2"}]))
        self.assertEqual(enricher.stats.enriched, 0)
        self.assertEqual(next(stream), {"customer": "1", "tier": "gold"})
        self.assertEqual(enricher.stats.enriched, 1)

    def test_stream_picks_up_a_changed_table(self):
        clock = FakeClock()
        table = LookupTable(self.path, "id", refresh_seconds=60, clock=clock)
        enricher = Enricher(table, "customer", fields=["tier"])
        stream = enricher.stream(iter([{"customer": "1"}, {"customer": "3"}]))
        self.assertEqual(next(stream)["tier"], "gold")
        self.write_csv("c.csv", ["id", "name", "tier"], [["1", "Ann", "gold"], ["3", "Cy", "pro"]])
        clock.advance(61)
        self.assertEqual(next(stream)["tier"], "pro")
        self.assertEqual(table.reloads, 1)

    def test_payload_is_cached(self):
        enricher = Enricher(self.table, "customer")
        enricher.enrich_all([{"customer": "1"}, {"customer": "1"}, {"customer": "1"}])
        self.assertEqual(enricher.cache_stats()["hits"], 2)

    def test_reload_forgets_cached_payloads(self):
        enricher = Enricher(self.table, "customer", fields=["tier"])
        self.assertEqual(enricher.enrich({"customer": "1"})["tier"], "gold")
        self.write_csv("c.csv", ["id", "name", "tier"], [["1", "Ann", "platinum"]])
        enricher.reload()
        self.assertEqual(enricher.enrich({"customer": "1"})["tier"], "platinum")


if __name__ == "__main__":
    unittest.main()
