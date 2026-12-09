"""End-to-end smoke test of the main flows."""

from __future__ import annotations

import unittest
from datetime import date

from stockroom import inventory, lowstock, reports, search, weekly

from tests.helpers import StoreTestCase


class StarterSmokeTests(StoreTestCase):
    def test_register_receive_issue_and_reports(self) -> None:
        self.seed()
        inventory.receive(self.store, "ab 12", 10, ref="PO-1")
        inventory.issue(self.store, "ab-12", 45, ref="SO-9")
        item = search.find(self.store, "AB-12")
        self.assertEqual(item.quantity, 5)
        self.assertEqual(reports.reconcile(self.store), [])
        low = [r.sku for r in lowstock.low_stock(self.store)]
        self.assertEqual(low, ["CD-34", "AB-12"])
        value = reports.inventory_value(self.store)
        self.assertEqual(value.total_cents, 5 * 12 + 3 * 3)
        rep = weekly.weekly_report(self.store, date(2024, 3, 4))
        self.assertEqual(rep.totals_by_reason["receive"], 10)
        self.assertEqual(rep.totals_by_reason["issue"], -45)
        self.assertIn("AB-12", rep.changed_items)

    def test_store_round_trips_through_disk(self) -> None:
        self.seed()
        snap = self.other_store().read()
        self.assertEqual(sorted(snap.items), ["AB-12", "CD-34", "EF-56"])
        self.assertEqual(snap.items["AB-12"].updated_at, self.clock.now())
        self.assertEqual(len(snap.movements), 2)
        self.assertEqual(len(snap.audit), 4)


if __name__ == "__main__":
    unittest.main()
