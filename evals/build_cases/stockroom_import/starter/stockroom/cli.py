"""Command line interface: ``python -m stockroom [--store PATH] COMMAND ...``.

Conventions:

* ``main(argv)`` returns the exit status: 0 success, 1 the command ran but
  reported problems (e.g. rejected records), 2 usage or ``StockroomError``.
* Expected failures (:class:`StockroomError`) print ``error: <message>`` to
  stderr; anything else is a bug and propagates.
* Commands are thin: parse arguments, call one library function, print.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Sequence

from . import config, export, inventory, locations, lowstock, movements, repair, reports, search, sync, weekly
from .clock import Clock
from .errors import StockroomError
from .money import format_money
from .sku import normalize_sku
from .storage import Store


def _int(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {text!r}") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stockroom", description="Small inventory service")
    parser.add_argument("--store", help=f"store file (default: ${config.STORE_ENV} or {config.DEFAULT_STORE_PATH})")
    parser.add_argument("--actor", default="cli", help="name recorded in the audit trail")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create an empty store")

    p = sub.add_parser("add-location", help="add a storage location")
    p.add_argument("code")
    p.add_argument("name")
    sub.add_parser("locations", help="list locations")

    p = sub.add_parser("add", help="register an item")
    p.add_argument("sku")
    p.add_argument("name")
    p.add_argument("--location", default=config.DEFAULT_LOCATION)
    p.add_argument("--quantity", type=_int, default=0)
    p.add_argument("--reorder-level", type=_int, default=config.DEFAULT_REORDER_LEVEL)
    p.add_argument("--cost", default="0")

    for name in ("receive", "issue"):
        p = sub.add_parser(name, help=f"{name} stock")
        p.add_argument("sku")
        p.add_argument("quantity", type=_int)
        p.add_argument("--ref", default="")

    p = sub.add_parser("count", help="record a stocktake count")
    p.add_argument("sku")
    p.add_argument("counted", type=_int)

    p = sub.add_parser("transfer", help="move an item to another location")
    p.add_argument("sku")
    p.add_argument("location")

    p = sub.add_parser("find", help="show one item")
    p.add_argument("sku")
    p = sub.add_parser("search", help="search items")
    p.add_argument("text")
    p.add_argument("--location")

    p = sub.add_parser("low-stock", help="items at or below their reorder level")
    p.add_argument("--location")
    sub.add_parser("value", help="inventory valuation")
    p = sub.add_parser("weekly", help="weekly activity report")
    p.add_argument("--week", help="any date in the week (YYYY-MM-DD); default: this week")
    p = sub.add_parser("history", help="movements of one item")
    p.add_argument("sku")
    sub.add_parser("reconcile", help="check quantities against the movement ledger")
    p = sub.add_parser("stock-at", help="what the movement ledger says is at a location")
    p.add_argument("location")
    sub.add_parser("repair", help="fix ledger drift")

    p = sub.add_parser("export", help="export items to CSV")
    p.add_argument("file")
    p.add_argument("--all", action="store_true", help="include archived items")

    p = sub.add_parser("sync-sales", help="book a webshop sales feed (JSON list)")
    p.add_argument("file")
    p = sub.add_parser("sync-prices", help="update unit costs from the supplier price list (CSV)")
    p.add_argument("file")
    return parser


def _print_item(item, out) -> None:
    print(
        f"{item.sku}  {item.name}\n"
        f"  location: {item.location}\n"
        f"  on hand:  {item.quantity} (reorder at {item.reorder_level})\n"
        f"  cost:     {format_money(item.unit_cost_cents)}\n"
        f"  updated:  {item.updated_at.isoformat()}",
        file=out,
    )


def run(args: argparse.Namespace, store: Store, out, err) -> int:
    cmd = args.command
    actor = args.actor
    if cmd == "init":
        store.initialize()
        print(f"initialized {store.path}", file=out)
    elif cmd == "add-location":
        loc = locations.add_location(store, args.code, args.name, actor=actor)
        print(f"added location {loc.code}", file=out)
    elif cmd == "locations":
        for loc in locations.list_locations(store):
            print(f"{loc.code:<10} {loc.name}", file=out)
    elif cmd == "add":
        item = inventory.register_item(
            store,
            args.sku,
            args.name,
            location=args.location,
            quantity=args.quantity,
            reorder_level=args.reorder_level,
            unit_cost=args.cost,
            actor=actor,
        )
        print(f"added {item.sku}", file=out)
    elif cmd in ("receive", "issue"):
        fn = inventory.receive if cmd == "receive" else inventory.issue
        item = fn(store, args.sku, args.quantity, ref=args.ref, actor=actor)
        print(f"{item.sku}: {item.quantity} on hand", file=out)
    elif cmd == "count":
        item = inventory.count(store, args.sku, args.counted, actor=actor)
        print(f"{item.sku}: {item.quantity} on hand", file=out)
    elif cmd == "transfer":
        item = inventory.transfer(store, args.sku, args.location, actor=actor)
        print(f"{item.sku}: now at {item.location}", file=out)
    elif cmd == "find":
        item = search.find(store, args.sku)
        if item is None:
            print(f"error: unknown SKU: {args.sku}", file=err)
            return 1
        _print_item(item, out)
    elif cmd == "search":
        for hit in search.search(store, args.text, location=args.location):
            print(f"{hit.item.sku:<12} {hit.item.name}", file=out)
    elif cmd == "low-stock":
        for line in lowstock.format_rows(lowstock.low_stock(store, location=args.location)):
            print(line, file=out)
    elif cmd == "value":
        val = reports.inventory_value(store)
        for code in sorted(val.by_location):
            print(f"{code:<10} {format_money(val.by_location[code]):>12}", file=out)
        print(f"{'TOTAL':<10} {format_money(val.total_cents):>12}", file=out)
    elif cmd == "weekly":
        day = date.fromisoformat(args.week) if args.week else store.clock.now().date()
        for line in weekly.format_report(weekly.weekly_report(store, weekly.monday_of(day))):
            print(line, file=out)
    elif cmd == "history":
        snap = store.read()
        for m in movements.history(snap, normalize_sku(args.sku)):
            print(f"{m.at.isoformat()} {m.reason:<9} {m.delta:+d} {m.ref}", file=out)
    elif cmd == "reconcile":
        drift = reports.reconcile(store)
        for d in drift:
            print(f"{d.sku}: on hand {d.quantity}, ledger {d.ledger}", file=out)
        return 1 if drift else 0
    elif cmd == "stock-at":
        code = args.location.strip().upper()
        for sku, qty in reports.location_ledger(store).get(code, {}).items():
            print(f"{sku:<12} {qty:>6}", file=out)
    elif cmd == "repair":
        fixed = repair.repair(store, actor=actor)
        print(f"repaired {len(fixed)} item(s)", file=out)
    elif cmd == "export":
        n = export.export_csv(store, args.file, include_archived=args.all)
        print(f"exported {n} item(s) to {args.file}", file=out)
    elif cmd == "sync-sales":
        with open(args.file, encoding="utf-8") as fh:
            orders = json.load(fh)
        result = sync.apply_sales(store, orders, actor=actor)
        print(f"applied={result.applied} duplicates={result.duplicates} rejected={len(result.rejected)}", file=out)
        for index, reason in result.rejected:
            print(f"record {index}: {reason}", file=err)
        return 1 if result.rejected else 0
    elif cmd == "sync-prices":
        result = sync.apply_prices(store, sync.read_price_list(args.file), actor=actor)
        print(f"applied={result.applied} unchanged={result.duplicates} rejected={len(result.rejected)}", file=out)
        for index, reason in result.rejected:
            print(f"record {index}: {reason}", file=err)
        return 1 if result.rejected else 0
    return 0


def main(argv: Sequence[str] | None = None, *, clock: Clock | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    store = Store(config.store_path_from_env(args.store), clock=clock)
    try:
        return run(args, store, sys.stdout, sys.stderr)
    except StockroomError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
