from __future__ import annotations

import csv
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout

from stockroom import cli, export

from tests.helpers import StoreTestCase


class CliTestCase(StoreTestCase):
    def cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--store", self.path, *argv], clock=self.clock)
        return code, out.getvalue(), err.getvalue()


class CliTests(CliTestCase):
    def test_add_receive_find(self) -> None:
        self.assertEqual(self.cli("add", "ab 12", "Hex bolt", "--quantity", "3", "--cost", "0.12")[0], 0)
        code, out, _ = self.cli("receive", "ab-12", "7", "--ref", "PO-1")
        self.assertEqual((code, out.strip()), (0, "AB-12: 10 on hand"))
        code, out, _ = self.cli("find", "AB-12")
        self.assertEqual(code, 0)
        self.assertIn("on hand:  10 (reorder at 5)", out)
        self.assertIn("cost:     0.12", out)

    def test_errors_exit_2(self) -> None:
        code, _, err = self.cli("issue", "ZZ-1", "1")
        self.assertEqual(code, 2)
        self.assertEqual(err.strip(), "error: unknown SKU: ZZ-1")

    def test_usage_error(self) -> None:
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["--store", self.path, "receive", "AB-12", "x"]), 2)

    def test_find_missing(self) -> None:
        code, _, err = self.cli("find", "nope")
        self.assertEqual(code, 1)
        self.assertIn("unknown SKU", err)

    def test_store_from_environment(self) -> None:
        os.environ["STOCKROOM_STORE"] = self.path
        self.addCleanup(os.environ.pop, "STOCKROOM_STORE", None)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["locations"], clock=self.clock), 0)
        self.assertIn("MAIN", out.getvalue())

    def test_reports(self) -> None:
        self.seed()
        code, out, _ = self.cli("low-stock")
        self.assertEqual(code, 0)
        self.assertIn("CD-34", out)
        code, out, _ = self.cli("value")
        self.assertIn("TOTAL", out)
        self.assertIn("4.89", out)
        code, out, _ = self.cli("weekly", "--week", "2024-03-07")
        self.assertTrue(out.startswith("Week of 2024-03-04: 2 movements"))
        code, out, _ = self.cli("history", "ab 12")
        self.assertIn("initial", out)

    def test_reconcile_and_repair(self) -> None:
        self.seed()
        self.assertEqual(self.cli("reconcile")[0], 0)
        with self.store.lock():
            item = self.store.get_item("CD-34")
            item.quantity = 5
            self.store.put_item(item)
        code, out, _ = self.cli("reconcile")
        self.assertEqual((code, out.strip()), (1, "CD-34: on hand 5, ledger 3"))
        self.assertEqual(self.cli("repair")[1].strip(), "repaired 1 item(s)")
        self.assertEqual(self.cli("reconcile")[0], 0)

    def test_sync_sales_command(self) -> None:
        self.seed()
        feed = os.path.join(self.tmp, "orders.json")
        with open(feed, "w", encoding="utf-8") as fh:
            json.dump([{"order_id": "1", "sku": "ab-12", "quantity": 2}, {"order_id": "2", "sku": "zz", "quantity": 1}], fh)
        code, out, err = self.cli("sync-sales", feed)
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), "applied=1 duplicates=0 rejected=1")
        self.assertIn("record 1: unknown SKU: ZZ", err)

    def test_sync_prices_command(self) -> None:
        self.seed()
        sheet = os.path.join(self.tmp, "prices.csv")
        with open(sheet, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write("SKU;Unit_Cost\r\nab-12;0,15\r\ncd-34;0,03\r\nzz;1\r\n")
        code, out, err = self.cli("--actor", "buyer", "sync-prices", sheet)
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), "applied=1 unchanged=1 rejected=1")
        self.assertIn("record 2: unknown SKU: ZZ", err)
        snap = self.store.read()
        self.assertEqual(snap.items["AB-12"].unit_cost_cents, 15)
        self.assertEqual(snap.audit[-1].actor, "buyer")

    def test_stock_at(self) -> None:
        self.seed()
        self.cli("transfer", "AB-12", "van-1")
        code, out, _ = self.cli("stock-at", "van-1")
        self.assertEqual((code, out.split()), (0, ["AB-12", "40"]))

    def test_location_commands(self) -> None:
        self.assertEqual(self.cli("add-location", "shelf-a", "Shelf A")[0], 0)
        code, out, _ = self.cli("locations")
        self.assertIn("SHELF-A", out)
        self.assertEqual(self.cli("add-location", "shelf-a", "Again")[0], 2)

    def test_count_and_transfer(self) -> None:
        self.seed()
        self.assertEqual(self.cli("count", "AB-12", "0")[1].strip(), "AB-12: 0 on hand")
        self.assertEqual(self.cli("transfer", "AB-12", "van-1")[1].strip(), "AB-12: now at VAN-1")


class ExportTests(CliTestCase):
    def test_export_columns_and_values(self) -> None:
        self.seed()
        target = os.path.join(self.tmp, "items.csv")
        code, out, _ = self.cli("export", target)
        self.assertEqual((code, out.strip()), (0, f"exported 3 item(s) to {target}"))
        with open(target, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(tuple(rows[0]), export.COLUMNS)
        self.assertEqual(
            rows[0],
            {"sku": "AB-12", "name": "Hex bolt M6", "quantity": "40", "location": "MAIN", "reorder_level": "5", "unit_cost": "0.12"},
        )
        self.assertEqual(rows[2]["reorder_level"], "0")

    def test_export_skips_archived_unless_all(self) -> None:
        self.seed()
        self.cli("count", "AB-12", "0")
        self.cli("--actor", "ops", "add", "ZZ-1", "Temp")
        from stockroom import inventory

        inventory.archive(self.store, "ZZ-1")
        self.assertEqual(len(export.export_rows(self.store)), 3)
        self.assertEqual(len(export.export_rows(self.store, include_archived=True)), 4)


if __name__ == "__main__":
    unittest.main()
