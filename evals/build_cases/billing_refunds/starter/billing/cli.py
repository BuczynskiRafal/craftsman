"""Command line for finance: ``python -m billing <command> STATE ...``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime, timezone

from . import dunning, exports, receipts, reports, statements
from .clock import parse_month
from .currency import normalize_currency
from .errors import BillingError
from .money import format_cents
from .service import BillingService


def _parse_day(text: str) -> datetime:
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"bad date {text!r}, expected YYYY-MM-DD") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="billing")
    sub = parser.add_subparsers(dest="command", required=True)
    rep = sub.add_parser("report", help="monthly revenue report")
    rep.add_argument("state")
    rep.add_argument("--month", required=True, help="YYYY-MM")
    rep.add_argument("--currency", default="USD")
    stm = sub.add_parser("statement", help="customer statement")
    stm.add_argument("state")
    stm.add_argument("customer_id")
    due = sub.add_parser("overdue", help="invoices to remind")
    due.add_argument("state")
    due.add_argument("--as-of", type=_parse_day, required=True)
    due.add_argument("--grace-days", type=int, default=0)
    cash = sub.add_parser("cash-tax", help="tax received in a month (cash-basis VAT return)")
    cash.add_argument("state")
    cash.add_argument("--month", required=True, help="YYYY-MM")
    cash.add_argument("--currency", default="USD")
    exp = sub.add_parser("export-ledger", help="write the ledger as CSV")
    exp.add_argument("state")
    exp.add_argument("output")
    return parser


def main(argv: Sequence[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    try:
        svc = BillingService.load(args.state)
        if args.command == "report":
            start, end = parse_month(args.month)
            print(reports.render(reports.revenue_report(svc, start, end, currency=args.currency)), file=out)
        elif args.command == "statement":
            statement = statements.customer_statement(svc, args.customer_id)
            for row in statement.rows:
                print(
                    f"{row.invoice_id} {row.status:<5} {row.issued_at:%Y-%m-%d} "
                    f"due {format_cents(row.balance_due_cents, statement.currency)}",
                    file=out,
                )
            print(f"balance due {format_cents(statement.balance_due_cents, statement.currency)}", file=out)
        elif args.command == "overdue":
            for item in dunning.overdue_invoices(svc, args.as_of, grace_days=args.grace_days):
                print(
                    f"{item.invoice_id} {item.customer_id} {item.days_overdue}d "
                    f"{format_cents(item.balance_due_cents, item.currency)}",
                    file=out,
                )
        elif args.command == "cash-tax":
            start, end = parse_month(args.month)
            currency = normalize_currency(args.currency)
            for code, cents in receipts.cash_basis_tax(svc, start, end, currency=currency).items():
                print(f"{code:<16} {format_cents(cents, currency):>14}", file=out)
        elif args.command == "export-ledger":
            exports.export_ledger(svc, args.output)
    except (BillingError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
