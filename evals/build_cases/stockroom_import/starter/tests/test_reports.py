from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone

from stockroom import inventory, lowstock, reports, weekly
from stockroom.models import Item

from tests.helpers import T0, StoreTestCase


class LowStockTests(StoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.seed()

    def test_threshold_is_inclusive_and_zero_disables(self) -> None:
        rows = lowstock.low_stock(self.store)
        # CD-34: 3 <= 10. EF-56 has 0 on hand but reorder_level 0: not tracked.
        self.assertEqual([r.sku for r in rows], ["CD-34"])
        inventory.issue(self.store, "AB-12", 35)
        rows = lowstock.low_stock(self.store)
        self.assertEqual([(r.sku, r.shortfall) for r in rows], [("CD-34", 7), ("AB-12", 0)])

    def test_rows_carry_location_name_and_last_movement(self) -> None:
        inventory.update_details(self.store, "EF-56", reorder_level=2)
        self.clock.advance(days=1)
        inventory.receive(self.store, "CD-34", 1)
        rows = {r.sku: r for r in lowstock.low_stock(self.store)}
        self.assertEqual(rows["EF-56"].location_name, "Service van 1")
        self.assertIsNone(rows["EF-56"].last_movement_at)
        self.assertEqual(rows["CD-34"].last_movement_at, T0 + timedelta(days=1))

    def test_filter_by_location(self) -> None:
        inventory.update_details(self.store, "EF-56", reorder_level=2)
        self.assertEqual([r.sku for r in lowstock.low_stock(self.store, location="van-1")], ["EF-56"])

    def test_archived_items_skipped(self) -> None:
        inventory.update_details(self.store, "EF-56", reorder_level=2)
        inventory.archive(self.store, "EF-56")
        self.assertNotIn("EF-56", [r.sku for r in lowstock.low_stock(self.store)])

    def test_format_rows(self) -> None:
        lines = lowstock.format_rows(lowstock.low_stock(self.store))
        self.assertEqual(len(lines), 1)
        self.assertIn("CD-34", lines[0])
        self.assertIn("2024-03-06", lines[0])


class ValuationTests(StoreTestCase):
    def test_value_by_location(self) -> None:
        self.seed()
        inventory.register_item(self.store, "GH-78", "Drill bit", location="VAN-1", quantity=2, unit_cost="4.99")
        val = reports.inventory_value(self.store)
        self.assertEqual(val.by_location, {"MAIN": 40 * 12 + 3 * 3, "VAN-1": 998})
        self.assertEqual(val.total_cents, 489 + 998)
        self.assertEqual(val.item_count, 4)


class LocationLedgerTests(StoreTestCase):
    def test_follows_transfers(self) -> None:
        self.seed()
        inventory.transfer(self.store, "AB-12", "van-1")
        inventory.issue(self.store, "AB-12", 5)
        self.assertEqual(
            reports.location_ledger(self.store),
            {"MAIN": {"CD-34": 3}, "VAN-1": {"AB-12": 35}},
        )


class ReconcileTests(StoreTestCase):
    def test_clean_store(self) -> None:
        self.seed()
        inventory.receive(self.store, "EF-56", 9)
        self.assertEqual(reports.reconcile(self.store), [])

    def test_drift_is_reported(self) -> None:
        self.seed()
        with self.store.lock():
            item = self.store.get_item("CD-34")
            item.quantity = 8
            self.store.put_item(item)
        drift = reports.reconcile(self.store)
        self.assertEqual([(d.sku, d.quantity, d.ledger) for d in drift], [("CD-34", 8, 3)])

    def test_item_without_movements_but_stock(self) -> None:
        with self.store.lock():
            self.store.put_item(Item("ZZ-1", "Ghost", "MAIN", 4, 0, 0, T0))
        self.assertEqual([(d.sku, d.ledger) for d in reports.reconcile(self.store)], [("ZZ-1", 0)])


class WeeklyTests(StoreTestCase):
    def test_week_bounds_are_half_open(self) -> None:
        start, end = weekly.week_bounds(date(2024, 3, 4))
        self.assertEqual(start, datetime(2024, 3, 4, tzinfo=timezone.utc))
        self.assertEqual(end - start, timedelta(days=7))

    def test_monday_of(self) -> None:
        self.assertEqual(weekly.monday_of(date(2024, 3, 10)), date(2024, 3, 4))
        self.assertEqual(weekly.monday_of(date(2024, 3, 4)), date(2024, 3, 4))

    def test_report_counts_only_the_week(self) -> None:
        self.seed()  # Wednesday 2024-03-06
        self.clock.advance(days=5)  # Monday 2024-03-11
        inventory.receive(self.store, "AB-12", 3)
        this_week = weekly.weekly_report(self.store, date(2024, 3, 4))
        next_week = weekly.weekly_report(self.store, date(2024, 3, 11))
        self.assertEqual(this_week.totals_by_reason, {"initial": 43})
        self.assertEqual(this_week.changed_items, ["CD-34", "EF-56"])
        self.assertEqual(next_week.totals_by_reason, {"receive": 3})
        self.assertEqual(next_week.changed_items, ["AB-12"])
        self.assertEqual(next_week.busiest_sku, "AB-12")

    def test_empty_week(self) -> None:
        self.seed()
        rep = weekly.weekly_report(self.store, date(2023, 1, 2))
        self.assertEqual((rep.movement_count, rep.changed_items, rep.busiest_sku), (0, [], None))
        self.assertEqual(weekly.format_report(rep)[0], "Week of 2023-01-02: 0 movements")

    def test_timestamps_in_other_offsets_compare_correctly(self) -> None:
        self.seed()
        late_sunday = datetime(2024, 3, 11, 0, 30, tzinfo=timezone(timedelta(hours=2)))
        self.clock = type(self.clock)(late_sunday)
        self.store.clock = self.clock
        inventory.receive(self.store, "AB-12", 1)
        rep = weekly.weekly_report(self.store, date(2024, 3, 4))
        self.assertEqual(rep.totals_by_reason.get("receive"), 1)


if __name__ == "__main__":
    unittest.main()
