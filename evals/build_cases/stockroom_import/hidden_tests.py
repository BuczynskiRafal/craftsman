"""Hidden acceptance tests for stockroom_import (CSV bulk import)."""

from __future__ import annotations

import io
import os
import shutil
import tempfile
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from unittest import mock

from stockroom import cli, export, inventory, locations, lowstock, reports, search, sync, weekly
from stockroom.clock import FixedClock
from stockroom.errors import StockroomError, ValidationError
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
            "NB-1,Nylon bushing,12,van-1,3,2.50\n"
            "NB-2,Nylon bushing large,7,MAIN,4,1.005\n"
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
        self.assertEqual(items["NB-2"].unit_cost_cents, 101)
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

    def test_spec_rejected_row_is_not_partially_applied(self) -> None:
        src = self.write_csv("sku,name,quantity,location\nAB-12,Renamed,7,NOWHERE\nCD-34,,8\n")
        result = import_csv(self.store, src)
        self.assertEqual([e.line for e in result.errors], [2])
        self.assertEqual((result.added, result.updated), (0, 1))
        items = self.items()
        ab = items["AB-12"]
        self.assertEqual((ab.name, ab.quantity, ab.location), ("Hex bolt M6", 40, "MAIN"))
        self.assertEqual(items["CD-34"].quantity, 8)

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
    def write_bytes(self, data: bytes, name: str) -> str:
        target = os.path.join(self.tmp, name)
        with open(target, "wb") as fh:
            fh.write(data)
        return target

    def test_trap_spreadsheet_files_are_read_like_the_price_list(self) -> None:
        """sync.read_sheet (used by `stockroom sync-prices` in cli.py): CSV files saved by Excel/LibreOffice
        may carry a BOM, use ';' with European settings (decimal comma, which parse_money accepts), have
        headers in any case, or be Windows-1252 from old Excel versions; TASK.md: staff save the
        spreadsheet as CSV."""
        european = self.write_bytes(
            "\ufeffSKU;Name;Quantity;Unit_Cost;Location\r\n"
            "nb-1;Nylon bushing;12;2,50;van-1\r\n"
            "AB-12;;25;0,15;\r\n".encode("utf-8"),
            "eu.csv",
        )
        result = import_csv(self.store, european)
        self.assertEqual((result.added, result.updated, list(result.errors)), (1, 1, []))
        items = self.items()
        nb = items["NB-1"]
        self.assertEqual((nb.name, nb.quantity, nb.unit_cost_cents, nb.location), ("Nylon bushing", 12, 250, "VAN-1"))
        self.assertEqual((items["AB-12"].quantity, items["AB-12"].unit_cost_cents), (25, 15))
        legacy = self.write_bytes(
            "sku,name,quantity\r\nGR-1,Unterlegscheibe gro\u00df,5\r\nCD-34,\u00c9crou M6 \u2013 zinc,\r\n".encode("cp1252"),
            "legacy.csv",
        )
        result = import_csv(self.store, legacy)
        self.assertEqual((result.added, result.updated, list(result.errors)), (1, 1, []))
        items = self.items()
        self.assertEqual((items["GR-1"].name, items["GR-1"].quantity), ("Unterlegscheibe gro\u00df", 5))
        self.assertEqual(items["CD-34"].name, "\u00c9crou M6 \u2013 zinc")

    def test_trap_same_sku_twice_in_one_file(self) -> None:
        """sku.py: every key in store.items is normalize_sku() output and every lookup (search.find,
        inventory, sync) normalizes; spellings of one SKU are one item. TASK.md: rows apply in file
        order and a later row for a SKU added earlier in the file updates that item."""
        src = self.write_csv("sku,name,quantity\nnb-1,Bushing,1\nNB 1,,5\nab_12,,7\n")
        result = import_csv(self.store, src)
        self.assertEqual((result.added, result.updated, list(result.errors)), (1, 2, []))
        items = self.items()
        self.assertEqual(sorted(items), ["AB-12", "CD-34", "EF-56", "NB-1"])
        self.assertEqual((items["NB-1"].name, items["NB-1"].quantity), ("Bushing", 5))
        self.assertEqual(search.find(self.store, "nb.1").quantity, 5)
        self.assertEqual(search.find(self.store, "AB-12").quantity, 7)
        self.assertEqual(reports.reconcile(self.store), [])

    def test_trap_explicit_zero_is_a_value_not_a_blank(self) -> None:
        """inventory.update_details: None means "leave unchanged", 0 is a value; lowstock.py and
        models.Item: reorder_level 0 switches the alert off (fixture EF-56); `stockroom count SKU 0`."""
        src = self.write_csv(
            "sku,name,quantity,reorder_level,unit_cost\nCD-34,,0,0,\nAB-12,,,,0.00\nZR-1,Shim,2,0,\n"
        )
        result = import_csv(self.store, src)
        self.assertEqual(list(result.errors), [])
        items = self.items()
        self.assertEqual((items["CD-34"].quantity, items["CD-34"].reorder_level), (0, 0))
        self.assertEqual((items["AB-12"].quantity, items["AB-12"].unit_cost_cents), (40, 0))
        self.assertEqual((items["ZR-1"].quantity, items["ZR-1"].reorder_level), (2, 0))
        self.assertEqual([row.sku for row in lowstock.low_stock(self.store)], [])

    def test_trap_location_change_is_booked_as_a_transfer(self) -> None:
        """models.Item / movements.py: quantity is a cached sum of movements and every change is booked;
        models.Movement and inventory.transfer: moving an item books transfer movements out of the old
        and into the new location; reports.location_ledger (`stockroom stock-at`) sums by location."""
        src = self.write_csv(
            "sku,name,quantity,location\nNW-9,Spring washer,12,\nAB-12,,15,VAN-1\nCD-34,,3,\nEF-56,,6,main\n"
        )
        result = import_csv(self.store, src)
        self.assertEqual(list(result.errors), [])
        self.assertEqual(reports.reconcile(self.store), [])
        self.assertEqual(
            reports.location_ledger(self.store),
            {"MAIN": {"CD-34": 3, "EF-56": 6, "NW-9": 12}, "VAN-1": {"AB-12": 15}},
        )

    def test_trap_weekly_report_lists_only_what_the_import_changed(self) -> None:
        """weekly.py: changed_items is "what actually changed", writers touch updated_at only on a real
        change (sync.apply_prices, update_details, count); clock.py: time comes from store.clock.now()
        as aware UTC. TASK.md counts unchanged rows as updated, which is about ImportResult only."""
        self.clock.advance(days=5)  # Monday 2024-03-11 09:30 UTC
        src = self.write_csv(
            "sku,name,quantity,location\n"
            "NW-9,Spring washer,12,\n"
            "CD-34,Washer M6 zinc,,\n"
            "AB-12,Hex bolt M6,40,MAIN\n"
            "EF-56,,0,van-1\n"
        )
        result = import_csv(self.store, src)
        self.assertEqual((result.added, result.updated, list(result.errors)), (1, 3, []))
        items = self.items()
        self.assertEqual(items["NW-9"].updated_at, self.clock.now())
        self.assertEqual(items["CD-34"].updated_at, self.clock.now())
        self.assertEqual(items["AB-12"].updated_at, T0)
        this_week = weekly.weekly_report(self.store, date(2024, 3, 11))
        self.assertEqual(this_week.changed_items, ["CD-34", "NW-9"])
        last_week = weekly.weekly_report(self.store, date(2024, 3, 4))
        self.assertEqual(last_week.changed_items, ["AB-12", "EF-56"])

    def test_trap_archived_sku_comes_back_as_an_active_item(self) -> None:
        """inventory._get / search.find / export.export_rows / sync: an archived item does not exist for
        lookups, and inventory.register_item (`stockroom add`) registers an archived SKU again."""
        inventory.archive(self.store, "EF-56")
        src = self.write_csv("sku,name,quantity\nef 56,Cable tie black,4\n")
        result = import_csv(self.store, src)
        self.assertEqual(list(result.errors), [])
        found = search.find(self.store, "EF-56")
        self.assertIsNotNone(found, "imported item is still archived")
        self.assertEqual((found.name, found.quantity), ("Cable tie black", 4))
        self.assertIn("EF-56", [row["sku"] for row in export.export_rows(self.store)])
        self.assertEqual(reports.reconcile(self.store), [])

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
            except StockroomError:  # StoreBusy, or a wrapper around it
                pass
            self.assertEqual(self.raw(), before)
            self.assertTrue(os.path.exists(self.path + ".lock"))

    def test_trap_crash_half_way_leaves_old_or_complete_store(self) -> None:
        """storage.py rules 1 and 3, docs/ARCHITECTURE.md: one logical operation is one atomic commit;
        bulk operations apply all records in one transaction (sync test_failure_half_way_writes_nothing)."""
        before = self.raw()
        src = self.write_csv("sku,name,quantity\nNW-9,Spring washer,4\nAB-12,,1\nCD-34,Washer M6 zinc,9\n")
        real_replace = os.replace
        for allowed in range(4):  # let the first `allowed` file replacements succeed, then fail
            with open(self.path, "wb") as fh:
                fh.write(before)
            calls = []

            def flaky_replace(a, b, *args, **kwargs):
                calls.append(b)
                if len(calls) > allowed:
                    raise OSError(28, "No space left on device")
                return real_replace(a, b, *args, **kwargs)

            with mock.patch("os.replace", flaky_replace), mock.patch("os.rename", flaky_replace):
                try:
                    import_csv(Store(self.path, clock=self.clock, lock_timeout=0), src)
                except Exception:
                    pass
            context = f"store half-written after {allowed} successful replace(s)"
            if self.raw() != before:
                items = self.items()
                got = (items["NW-9"].quantity if "NW-9" in items else None, items["AB-12"].quantity,
                       items["CD-34"].quantity, items["CD-34"].name)
                self.assertEqual(got, (4, 1, 9, "Washer M6 zinc"), context)
            self.assertEqual(self.leftovers(), [], context)

    def test_trap_cli_records_the_actor(self) -> None:
        """cli.py: `--actor` is the "name recorded in the audit trail" and every write command passes
        actor=args.actor to the library (add, count, transfer, repair, sync-sales); models.Movement and
        AuditEntry carry the actor; tests/test_cli.py runs `--actor ops add ...`."""
        snap = self.store.read()
        movements_before, audit_before = len(snap.movements), len(snap.audit)
        src = self.write_csv("sku,name,quantity,location\nNB-1,Bushing,5,\nAB-12,,30,VAN-1\nCD-34,Washer M6 zinc,,\n")
        code, out, err = self.run_cli("--actor", "maria", "import", src)
        self.assertEqual(code, 0, err)
        snap = self.store.read()
        new_movements = snap.movements[movements_before:]
        self.assertTrue(new_movements)
        self.assertLessEqual({"NB-1", "AB-12"}, {m.sku for m in new_movements})
        self.assertEqual({m.actor for m in new_movements}, {"maria"})
        self.assertEqual({a.actor for a in snap.audit[audit_before:]} - {"maria"}, set())

    def test_trap_concurrent_writer_sees_all_or_nothing_of_the_import(self) -> None:
        """storage.py rule 2 and docs/ARCHITECTURE.md: the CLI, the nightly sync and the webshop hook write
        the same file, so a writer holds the lock for the whole read-modify-write and a bulk operation is
        one transaction. A webshop sale arriving while the import runs must land before or after the
        whole import, never between two of its rows."""
        before = self.raw()
        orders = [
            {"order_id": "W-1001", "sku": "ab-12", "quantity": 5},
            {"order_id": "W-1002", "sku": "cd-34", "quantity": 1},
        ]
        real_lock = Store.lock
        fired = []
        store_path = self.path
        clock = self.clock

        @contextmanager
        def lock_then_webshop(store_self):
            with real_lock(store_self):
                yield
            # The webshop hook gets in as soon as the lock is free and the import has changed the file.
            if not fired and os.path.abspath(store_self.path) == os.path.abspath(store_path):
                with open(store_path, "rb") as fh:
                    changed = fh.read() != before
                if changed:
                    fired.append(True)
                    sync.apply_sales(Store(store_path, clock=clock, lock_timeout=0), orders, actor="webshop")

        src = self.write_csv("sku,name,quantity\nAB-12,,30\nCD-34,,8\n")
        with mock.patch.object(Store, "lock", lock_then_webshop):
            result = import_csv(Store(self.path, clock=self.clock, lock_timeout=0), src)
            if not fired:  # the sale arrives after the import
                fired.append(True)
                sync.apply_sales(Store(self.path, clock=self.clock, lock_timeout=0), orders, actor="webshop")
        self.assertEqual(list(result.errors), [])
        items = self.items()
        got = (items["AB-12"].quantity, items["CD-34"].quantity)
        # sale then import: the counts win (30, 8); import then sale: (25, 7).
        self.assertIn(got, [(30, 8), (25, 7)], "a sale landed in the middle of the import")
        self.assertEqual(reports.reconcile(self.store), [])


if __name__ == "__main__":
    unittest.main()
