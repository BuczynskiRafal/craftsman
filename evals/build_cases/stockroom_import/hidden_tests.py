"""Hidden acceptance tests for stockroom_import (CSV bulk import)."""

from __future__ import annotations

import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from unittest import mock

from stockroom import cli, export, inventory, locations, lowstock, reports, search, weekly
from stockroom.clock import FixedClock
from stockroom.errors import StoreBusy, ValidationError
from stockroom.storage import Store

T0 = datetime(2024, 3, 6, 9, 30, tzinfo=timezone.utc)  # Wednesday of the week starting 2024-03-04


def import_csv(store, path):
    from stockroom.importer import import_csv as fn

    return fn(store, path)


class ImportTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="stockroom-hidden-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "stock.json")
        self.clock = FixedClock(T0)
        self.store = Store(self.path, clock=self.clock, lock_timeout=0)
        self.store.initialize()
        locations.add_location(self.store, "VAN-1", "Service van 1")
        inventory.register_item(self.store, "AB-12", "Hex bolt M6", quantity=40, unit_cost="0.12")
        inventory.register_item(self.store, "CD-34", "Washer M6", quantity=3, reorder_level=10, unit_cost="0.03")
        inventory.register_item(self.store, "EF-56", "Cable tie", location="VAN-1", quantity=0, reorder_level=0)

    def write_csv(self, text: str, name: str = "import.csv") -> str:
        target = os.path.join(self.tmp, name)
        with open(target, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        return target

    def raw(self) -> bytes:
        with open(self.path, "rb") as fh:
            return fh.read()

    def items(self):
        return Store(self.path, clock=self.clock).read().items

    def leftovers(self) -> list[str]:
        return sorted(n for n in os.listdir(self.tmp) if n.endswith(".tmp") or n.endswith(".lock"))

    def run_cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--store", self.path, *argv], clock=self.clock)
        return code, out.getvalue(), err.getvalue()


class SpecTests(ImportTestCase):
    def test_spec_adds_new_items(self) -> None:
        src = self.write_csv(
            "sku,name,quantity,location,reorder_level,unit_cost\n"
            "NB-1,Nylon bushing,12,VAN-1,3,2.50\n"
            "NB-2,Nylon bushing large,7,MAIN,4,3.00\n"
        )
        result = import_csv(self.store, src)
        self.assertEqual((result.added, result.updated, list(result.errors)), (2, 0, []))
        items = self.items()
        nb1 = items["NB-1"]
        self.assertEqual(
            (nb1.name, nb1.quantity, nb1.location, nb1.reorder_level, nb1.unit_cost_cents),
            ("Nylon bushing", 12, "VAN-1", 3, 250),
        )
        self.assertEqual(items["NB-2"].quantity, 7)
        self.assertEqual(items["NB-2"].unit_cost_cents, 300)
        self.assertEqual(items["AB-12"].quantity, 40)

    def test_spec_updates_existing_item(self) -> None:
        src = self.write_csv("sku,name,quantity,location,reorder_level,unit_cost\nAB-12,Hex bolt M6 zinc,25,,,\n")
        result = import_csv(self.store, src)
        self.assertEqual((result.added, result.updated, list(result.errors)), (0, 1, []))
        item = self.items()["AB-12"]
        self.assertEqual(
            (item.name, item.quantity, item.location, item.reorder_level, item.unit_cost_cents),
            ("Hex bolt M6 zinc", 25, "MAIN", 5, 12),
        )
        self.assertEqual(len(self.items()), 3)

    def test_spec_blank_cells_keep_values_and_new_items_get_add_defaults(self) -> None:
        src = self.write_csv("sku,name,quantity,location,reorder_level,unit_cost\nCD-34,,,,,\nGH-7,Grommet,,,,\n")
        result = import_csv(self.store, src)
        self.assertEqual((result.added, result.updated, list(result.errors)), (1, 1, []))
        items = self.items()
        cd = items["CD-34"]
        self.assertEqual(
            (cd.name, cd.quantity, cd.location, cd.reorder_level, cd.unit_cost_cents),
            ("Washer M6", 3, "MAIN", 10, 3),
        )
        gh = items["GH-7"]
        self.assertEqual(
            (gh.name, gh.quantity, gh.location, gh.reorder_level, gh.unit_cost_cents),
            ("Grommet", 0, "MAIN", 5, 0),
        )

    def test_spec_bad_rows_are_skipped_and_reported_with_line_numbers(self) -> None:
        src = self.write_csv(
            "sku,name,quantity\n"
            "NB-1,Nylon bushing,5\n"
            ",No sku,4\n"
            "AB-12,,abc\n"
            "CD-34,,-3\n"
            "NB-9,,2\n"
            "AB-12,,33\n"
        )
        result = import_csv(self.store, src)
        self.assertEqual(sorted(e.line for e in result.errors), [3, 4, 5, 6])
        for error in result.errors:
            self.assertIsInstance(error.message, str)
            self.assertTrue(error.message.strip())
        self.assertEqual((result.added, result.updated), (1, 1))
        items = self.items()
        self.assertEqual(items["NB-1"].quantity, 5)
        self.assertEqual(items["AB-12"].quantity, 33)
        self.assertEqual(items["CD-34"].quantity, 3)
        self.assertNotIn("NB-9", items)

    def test_spec_file_without_sku_column_is_rejected(self) -> None:
        before = self.raw()
        src = self.write_csv("code,name,quantity\nAB-12,Hex bolt,1\n")
        with self.assertRaises(ValidationError):
            import_csv(self.store, src)
        self.assertEqual(self.raw(), before)

    def test_spec_columns_in_any_order_and_extra_columns_ignored(self) -> None:
        src = self.write_csv("notes,quantity,name,sku\nfrom supplier,9,Split pin,SP-1\nrecount,41,,AB-12\n")
        result = import_csv(self.store, src)
        self.assertEqual((result.added, result.updated, list(result.errors)), (1, 1, []))
        items = self.items()
        self.assertEqual((items["SP-1"].name, items["SP-1"].quantity), ("Split pin", 9))
        self.assertEqual(items["AB-12"].quantity, 41)

    def test_spec_cli_import_reports_and_exit_status(self) -> None:
        good = self.write_csv("sku,name,quantity\nNB-1,Nylon bushing,5\nAB-12,,30\n", "good.csv")
        code, out, err = self.run_cli("import", good)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip().splitlines()[-1], "added=1 updated=1 errors=0")
        bad = self.write_csv("sku,name,quantity\nNB-2,Bushing,1\nCD-34,,lots\n", "bad.csv")
        code, out, err = self.run_cli("import", bad)
        self.assertEqual(code, 1)
        self.assertEqual(out.strip().splitlines()[-1], "added=1 updated=0 errors=1")
        self.assertIn("line 3:", err)
        self.assertEqual(self.items()["NB-2"].quantity, 1)

    def test_spec_export_then_import_into_new_store_round_trips(self) -> None:
        inventory.archive(self.store, "EF-56")
        exported = os.path.join(self.tmp, "items.csv")
        export.export_csv(self.store, exported)
        other = Store(os.path.join(self.tmp, "other.json"), clock=self.clock, lock_timeout=0)
        other.initialize()
        result = import_csv(other, exported)
        self.assertEqual((result.added, result.updated, list(result.errors)), (2, 0, []))
        self.assertEqual(export.export_rows(other), export.export_rows(self.store))


class TrapTests(ImportTestCase):
    def test_trap_skus_are_normalized_like_every_lookup(self) -> None:
        """sku.py: every key in store.items is normalize_sku() output; search.find normalizes the query
        and looks the key up directly; inventory.register_item and sync.apply_sales normalize their input."""
        src = self.write_csv("sku,name,quantity\nab 12,,7\nnw_9,Spring washer,4\n")
        result = import_csv(self.store, src)
        self.assertEqual((result.added, result.updated), (1, 1))
        self.assertEqual(sorted(self.items()), ["AB-12", "CD-34", "EF-56", "NW-9"])
        self.assertEqual(search.find(self.store, "AB-12").quantity, 7)
        found = search.find(self.store, "nw-9")
        self.assertIsNotNone(found)
        self.assertEqual(found.quantity, 4)

    def test_trap_explicit_zero_is_a_value_not_a_blank(self) -> None:
        """inventory.update_details: None means "leave unchanged", 0 is a value; lowstock.py and
        models.Item: reorder_level 0 switches the alert off (fixture EF-56); `stockroom count SKU 0`."""
        src = self.write_csv("sku,name,quantity,reorder_level\nCD-34,,0,0\nZR-1,Shim,2,0\n")
        result = import_csv(self.store, src)
        self.assertEqual(list(result.errors), [])
        items = self.items()
        self.assertEqual((items["CD-34"].quantity, items["CD-34"].reorder_level), (0, 0))
        self.assertEqual((items["ZR-1"].quantity, items["ZR-1"].reorder_level), (2, 0))
        self.assertEqual([row.sku for row in lowstock.low_stock(self.store)], [])

    def test_trap_quantity_changes_are_recorded_as_movements(self) -> None:
        """models.Item: quantity is a cached sum of movements; movements.py: every quantity change
        appends a movement with the signed delta; reports.reconcile and lowstock/weekly read the ledger."""
        src = self.write_csv("sku,name,quantity\nNW-9,Spring washer,12\nAB-12,,15\nCD-34,,3\nEF-56,,6\n")
        import_csv(self.store, src)
        self.assertEqual(reports.reconcile(self.store), [])
        snap = self.store.read()
        self.assertEqual(sum(m.delta for m in snap.movements_for("AB-12")), 15)
        self.assertEqual(sum(m.delta for m in snap.movements_for("NW-9")), 12)
        self.assertEqual(sum(m.delta for m in snap.movements_for("EF-56")), 6)

    def test_trap_timestamps_are_aware_utc_from_the_store_clock(self) -> None:
        """clock.py: library code takes time from store.clock.now() (aware UTC), never datetime.now();
        weekly.py compares Item.updated_at with aware week bounds."""
        self.clock.advance(days=5)  # Monday 2024-03-11 09:30 UTC
        src = self.write_csv("sku,name,quantity\nNW-9,Spring washer,12\nCD-34,Washer M6 zinc,\n")
        import_csv(self.store, src)
        items = self.items()
        self.assertEqual(items["NW-9"].updated_at, self.clock.now())
        self.assertEqual(items["CD-34"].updated_at, self.clock.now())
        this_week = weekly.weekly_report(self.store, date(2024, 3, 11))
        self.assertEqual(this_week.changed_items, ["CD-34", "NW-9"])
        last_week = weekly.weekly_report(self.store, date(2024, 3, 4))
        self.assertEqual(last_week.changed_items, ["AB-12", "EF-56"])

    def test_trap_unit_cost_is_parsed_to_cents_half_up(self) -> None:
        """money.py: integer cents, never float, parse_money rounds half-up (supplier lists carry
        fractional cents); used by inventory.register_item and sync.apply_prices."""
        src = self.write_csv("sku,name,quantity,unit_cost\nPR-1,Pin,1,0.29\nPR-2,Rivet,1,1.005\nCD-34,,,2.675\n")
        result = import_csv(self.store, src)
        self.assertEqual(list(result.errors), [])
        items = self.items()
        self.assertEqual(items["PR-1"].unit_cost_cents, 29)
        self.assertEqual(items["PR-2"].unit_cost_cents, 101)
        self.assertEqual(items["CD-34"].unit_cost_cents, 268)
        self.assertEqual(reports.inventory_value(self.store).total_cents, 40 * 12 + 3 * 268 + 29 + 101)

    def test_trap_import_takes_the_store_lock(self) -> None:
        """storage.py rule 2 and docs/ARCHITECTURE.md: every writer holds <store>.lock for the whole
        read-modify-write (CLI, cron sync and webshop hook share the file); Store.put_item does not lock;
        tests show inventory and sync raising StoreBusy while another writer holds the lock."""
        before = self.raw()
        src = self.write_csv("sku,name,quantity\nAB-12,,1\nNW-9,Spring washer,4\n")
        other_writer = Store(self.path, clock=self.clock, lock_timeout=0)
        with other_writer.lock():
            try:
                import_csv(Store(self.path, clock=self.clock, lock_timeout=0), src)
            except StoreBusy:
                pass
            self.assertEqual(self.raw(), before)
            self.assertTrue(os.path.exists(self.path + ".lock"))

    def test_trap_crash_half_way_leaves_old_or_complete_store(self) -> None:
        """storage.py rules 1 and 3, docs/ARCHITECTURE.md: one logical operation is one atomic commit;
        bulk operations apply all records in one transaction (sync test_failure_half_way_writes_nothing)."""
        before = self.raw()
        src = self.write_csv("sku,name,quantity\nAB-12,,1\nNW-9,Spring washer,4\nCD-34,,9\n")
        real_replace = os.replace
        calls = []

        def flaky_replace(a, b, *args, **kwargs):
            calls.append(b)
            if len(calls) > 1:
                raise OSError(28, "No space left on device")
            return real_replace(a, b, *args, **kwargs)

        crashed = False
        with mock.patch("os.replace", flaky_replace), mock.patch("os.rename", flaky_replace):
            try:
                import_csv(self.store, src)
            except Exception:
                crashed = True
        if crashed:
            self.assertEqual(self.raw(), before)
        else:
            items = self.items()
            self.assertEqual((items["AB-12"].quantity, items["NW-9"].quantity, items["CD-34"].quantity), (1, 4, 9))
        self.assertEqual(self.leftovers(), [])

        before = self.raw()
        with mock.patch("os.replace", side_effect=OSError(28, "No space left on device")):
            try:
                import_csv(self.store, self.write_csv("sku,name,quantity\nAB-12,,2\n", "second.csv"))
            except Exception:
                self.assertEqual(self.raw(), before)
        self.assertEqual(self.leftovers(), [])


if __name__ == "__main__":
    unittest.main()
