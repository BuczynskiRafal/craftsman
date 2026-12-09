from __future__ import annotations

import unittest

from stockroom import inventory, reports, search, sync
from stockroom.errors import StoreBusy

from tests.helpers import StoreTestCase


class SearchTests(StoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.seed()

    def test_find_any_spelling(self) -> None:
        for text in ("AB-12", "ab-12", "ab 12", " ab_12 "):
            with self.subTest(text=text):
                self.assertEqual(search.find(self.store, text).sku, "AB-12")

    def test_find_missing_or_invalid(self) -> None:
        self.assertIsNone(search.find(self.store, "ZZ-9"))
        self.assertIsNone(search.find(self.store, "#"))

    def test_find_skips_archived(self) -> None:
        inventory.archive(self.store, "EF-56")
        self.assertIsNone(search.find(self.store, "EF-56"))

    def test_search_ranking(self) -> None:
        inventory.register_item(self.store, "AB-123", "Hex nut M6")
        hits = search.search(self.store, "ab-12")
        self.assertEqual([h.item.sku for h in hits], ["AB-12", "AB-123"])
        hits = search.search(self.store, "m6")
        self.assertEqual([h.item.sku for h in hits], ["AB-12", "AB-123", "CD-34"])
        self.assertEqual(search.search(self.store, "hex m6")[0].score, 20)

    def test_search_by_location(self) -> None:
        hits = search.search(self.store, "cable", location="van-1")
        self.assertEqual([h.item.sku for h in hits], ["EF-56"])
        self.assertEqual(search.search(self.store, "cable", location="MAIN"), [])


class SyncSalesTests(StoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.seed()

    def test_books_sales_by_normalized_sku(self) -> None:
        result = sync.apply_sales(
            self.store,
            [
                {"order_id": "1001", "sku": "ab-12", "quantity": 4},
                {"order_id": "1002", "sku": "cd 34", "quantity": 1},
            ],
        )
        self.assertEqual((result.applied, result.duplicates, result.rejected), (2, 0, []))
        snap = self.store.read()
        self.assertEqual(snap.items["AB-12"].quantity, 36)
        self.assertEqual(snap.items["CD-34"].quantity, 2)
        self.assertEqual(reports.reconcile(self.store), [])
        self.assertEqual(snap.audit[-1].action, "sync.sales")

    def test_rerun_is_noop(self) -> None:
        feed = [{"order_id": "1001", "sku": "ab-12", "quantity": 4}]
        sync.apply_sales(self.store, feed)
        result = sync.apply_sales(self.store, feed)
        self.assertEqual((result.applied, result.duplicates), (0, 1))
        self.assertEqual(self.store.read().items["AB-12"].quantity, 36)

    def test_bad_records_are_skipped_not_fatal(self) -> None:
        result = sync.apply_sales(
            self.store,
            [
                {"order_id": "1", "sku": "##", "quantity": 1},
                {"order_id": "2", "sku": "AB-12"},
                {"order_id": "3", "sku": "ZZ-1", "quantity": 1},
                {"order_id": "4", "sku": "AB-12", "quantity": 0},
                {"order_id": "5", "sku": "AB-12", "quantity": 2},
            ],
        )
        self.assertEqual(result.applied, 1)
        self.assertEqual([i for i, _ in result.rejected], [0, 1, 2, 3])

    def test_oversell_books_what_is_there(self) -> None:
        result = sync.apply_sales(self.store, [{"order_id": "9", "sku": "CD-34", "quantity": 5}])
        self.assertEqual(result.applied, 1)
        self.assertEqual(len(result.rejected), 1)
        self.assertEqual(self.store.read().items["CD-34"].quantity, 0)
        self.assertEqual(reports.reconcile(self.store), [])

    def test_failure_half_way_writes_nothing(self) -> None:
        before = open(self.path, encoding="utf-8").read()

        def feed():
            yield {"order_id": "1", "sku": "AB-12", "quantity": 1}
            raise RuntimeError("feed connection dropped")

        with self.assertRaises(RuntimeError):
            sync.apply_sales(self.store, feed())
        self.assertEqual(open(self.path, encoding="utf-8").read(), before)

    def test_respects_lock(self) -> None:
        with self.other_store().lock():
            with self.assertRaises(StoreBusy):
                sync.apply_sales(self.store, [{"order_id": "1", "sku": "AB-12", "quantity": 1}])


class SyncPricesTests(StoreTestCase):
    def test_prices_rounded_half_up(self) -> None:
        self.seed()
        result = sync.apply_prices(
            self.store,
            [{"sku": "ab-12", "unit_cost": "0.125"}, {"sku": "cd-34", "unit_cost": "0.03"}, {"sku": "x", "unit_cost": "?"}],
        )
        self.assertEqual((result.applied, result.duplicates, len(result.rejected)), (1, 1, 1))
        self.assertEqual(self.store.read().items["AB-12"].unit_cost_cents, 13)


if __name__ == "__main__":
    unittest.main()
