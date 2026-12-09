from __future__ import annotations

import unittest

from stockroom import inventory, movements, reports
from stockroom.errors import DuplicateError, InsufficientStock, NotFoundError, ValidationError

from tests.helpers import T0, StoreTestCase


class RegisterTests(StoreTestCase):
    def test_register_normalizes_sku_and_defaults(self) -> None:
        item = inventory.register_item(self.store, " ab_12 ", "Hex bolt")
        self.assertEqual(item.sku, "AB-12")
        self.assertEqual(item.location, "MAIN")
        self.assertEqual(item.quantity, 0)
        self.assertEqual(item.reorder_level, 5)
        self.assertEqual(item.unit_cost_cents, 0)
        self.assertEqual(item.updated_at, T0)
        self.assertIn("AB-12", self.store.read().items)

    def test_register_with_opening_stock_records_initial_movement(self) -> None:
        inventory.register_item(self.store, "AB-12", "Hex bolt", quantity=7, unit_cost="0.29")
        snap = self.store.read()
        self.assertEqual(snap.items["AB-12"].unit_cost_cents, 29)
        moves = snap.movements_for("AB-12")
        self.assertEqual([(m.delta, m.reason) for m in moves], [(7, "initial")])
        self.assertEqual(reports.reconcile(self.store), [])

    def test_zero_reorder_level_is_kept(self) -> None:
        item = inventory.register_item(self.store, "AB-12", "Hex bolt", reorder_level=0)
        self.assertEqual(item.reorder_level, 0)

    def test_duplicate_sku_in_other_spelling(self) -> None:
        inventory.register_item(self.store, "AB-12", "Hex bolt")
        with self.assertRaises(DuplicateError):
            inventory.register_item(self.store, "ab 12", "Other bolt")

    def test_unknown_location(self) -> None:
        with self.assertRaises(NotFoundError):
            inventory.register_item(self.store, "AB-12", "Hex bolt", location="NOWHERE")

    def test_validation(self) -> None:
        with self.assertRaises(ValidationError):
            inventory.register_item(self.store, "AB-12", "  ")
        with self.assertRaises(ValidationError):
            inventory.register_item(self.store, "AB-12", "Bolt", quantity=-1)
        with self.assertRaises(ValidationError):
            inventory.register_item(self.store, "AB-12", "Bolt", quantity=True)
        with self.assertRaises(ValidationError):
            inventory.register_item(self.store, "", "Bolt")
        with self.assertRaises(ValidationError):
            inventory.register_item(self.store, "AB-12", "Bolt", unit_cost="cheap")
        self.assertEqual(self.store.read().items, {})


class StockTests(StoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.seed()

    def test_receive_and_issue(self) -> None:
        inventory.receive(self.store, "ab-12", 5, ref="PO-7")
        self.clock.advance(hours=1)
        item = inventory.issue(self.store, "AB-12", 15, ref="SO-1")
        self.assertEqual(item.quantity, 30)
        self.assertEqual(item.updated_at, self.clock.now())
        moves = movements.history(self.store.read(), "AB-12")
        self.assertEqual([(m.reason, m.delta, m.ref) for m in moves], [("initial", 40, ""), ("receive", 5, "PO-7"), ("issue", -15, "SO-1")])

    def test_issue_more_than_on_hand(self) -> None:
        with self.assertRaises(InsufficientStock):
            inventory.issue(self.store, "CD-34", 4)
        self.assertEqual(self.store.read().items["CD-34"].quantity, 3)

    def test_receive_requires_positive_quantity(self) -> None:
        for bad in (0, -2, 1.5, "3"):
            with self.assertRaises(ValidationError):
                inventory.receive(self.store, "AB-12", bad)  # type: ignore[arg-type]

    def test_count_sets_quantity_and_records_delta(self) -> None:
        inventory.count(self.store, "AB-12", 0)
        snap = self.store.read()
        self.assertEqual(snap.items["AB-12"].quantity, 0)
        self.assertEqual(snap.movements[-1].delta, -40)
        self.assertEqual(snap.movements[-1].reason, "count")
        self.assertEqual(reports.reconcile(self.store), [])

    def test_count_unchanged_records_no_movement(self) -> None:
        before = len(self.store.read().movements)
        self.clock.advance(hours=1)
        inventory.count(self.store, "AB-12", 40)
        snap = self.store.read()
        self.assertEqual(len(snap.movements), before)
        self.assertEqual(snap.items["AB-12"].updated_at, T0)
        self.assertEqual(snap.audit[-1].action, "stock.count")

    def test_transfer_moves_stock(self) -> None:
        item = inventory.transfer(self.store, "AB-12", "van-1")
        self.assertEqual(item.location, "VAN-1")
        snap = self.store.read()
        last_two = [(m.location, m.delta) for m in snap.movements[-2:]]
        self.assertEqual(last_two, [("MAIN", -40), ("VAN-1", 40)])
        self.assertEqual(reports.reconcile(self.store), [])

    def test_unknown_sku(self) -> None:
        with self.assertRaises(NotFoundError):
            inventory.receive(self.store, "ZZ-1", 1)


class DetailsTests(StoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.seed()

    def test_none_leaves_fields_unchanged_zero_is_a_value(self) -> None:
        item = inventory.update_details(self.store, "CD-34", reorder_level=0)
        self.assertEqual(item.reorder_level, 0)
        self.assertEqual(item.name, "Washer M6")
        item = inventory.update_details(self.store, "CD-34", unit_cost=0)
        self.assertEqual(item.unit_cost_cents, 0)
        item = inventory.update_details(self.store, "CD-34", name="Washer M6 zinc")
        self.assertEqual((item.name, item.reorder_level, item.unit_cost_cents), ("Washer M6 zinc", 0, 0))

    def test_update_records_audit_only_when_changed(self) -> None:
        before = len(self.store.read().audit)
        inventory.update_details(self.store, "AB-12", name="Hex bolt M6")
        self.assertEqual(len(self.store.read().audit), before)
        inventory.update_details(self.store, "AB-12", unit_cost="1.005")
        snap = self.store.read()
        self.assertEqual(snap.items["AB-12"].unit_cost_cents, 101)
        self.assertEqual(snap.audit[-1].action, "item.update")

    def test_archive_requires_zero_stock(self) -> None:
        with self.assertRaises(ValidationError):
            inventory.archive(self.store, "AB-12")
        inventory.archive(self.store, "EF-56")
        self.assertTrue(self.store.read().items["EF-56"].archived)
        with self.assertRaises(NotFoundError):
            inventory.receive(self.store, "EF-56", 1)

    def test_reregister_archived_item(self) -> None:
        inventory.archive(self.store, "EF-56")
        item = inventory.register_item(self.store, "EF-56", "Cable tie 300mm", quantity=4)
        self.assertFalse(item.archived)
        self.assertEqual(reports.reconcile(self.store), [])


if __name__ == "__main__":
    unittest.main()
