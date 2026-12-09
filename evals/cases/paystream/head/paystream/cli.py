"""Command line: ``python3 -m paystream [--data FILE] [--config FILE] COMMAND ...``.

Every command loads the store, does its work and saves the store only when it succeeded. Errors
(any PaystreamError) are printed to stderr with exit status 2. Amounts on the command line are
written in currency units ("29.00") and handled in cents.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path
from typing import Sequence, TextIO

from paystream import ledger as gl
from paystream import (
    aging,
    catalog as catalog_mod,
    clock as clock_mod,
    config,
    credit_notes,
    dunning,
    export,
    invoices,
    money,
    mrr,
    payments,
    posting,
    refunds,
    renewals,
    subscriptions,
    taxreport,
    validation,
)
from paystream.errors import PaystreamError, ValidationError
from paystream.formatting import key_values, table
from paystream.gateway import GatewayClient, HttpTransport, SandboxTransport
from paystream.models import Customer
from paystream.store import Store

DEFAULT_DATA = "paystream.json"


class Context:
    def __init__(self, args: argparse.Namespace, clock, gateway: GatewayClient | None, out: TextIO) -> None:
        self.args = args
        self.settings = config.load(Path(args.config) if args.config else None)
        self.catalog = (
            catalog_mod.load(self.settings.catalog_path) if self.settings.catalog_path else catalog_mod.builtin()
        )
        self.store = Store.load(Path(args.data))
        self.today = clock_mod.parse_date(args.today) if args.today else clock.today()
        self._gateway = gateway
        self.out = out

    @property
    def gateway(self) -> GatewayClient:
        if self._gateway is None:
            if self.settings.gateway == "http":
                key = os.environ.get(self.settings.gateway_key_env, "")
                self._gateway = GatewayClient(HttpTransport(self.settings.gateway_url, key))
            else:
                self._gateway = GatewayClient(SandboxTransport())
        return self._gateway

    def money(self, cents: int) -> str:
        return money.format_money(cents, self.settings.currency)

    def print(self, text: str = "") -> None:
        print(text, file=self.out)


# -- customers -----------------------------------------------------------------------------------


def cmd_customer_add(ctx: Context) -> int:
    a = ctx.args
    customer = Customer(
        id=ctx.store.ids.next("customer"),
        name=validation.name(a.name),
        email=validation.email(a.email),
        region=validation.region(a.region),
        currency=ctx.settings.currency,
        gateway_ref=a.card or "",
        created_on=ctx.today,
    )
    ctx.store.add_customer(customer)
    ctx.store.save()
    ctx.print(customer.id)
    return 0


def cmd_customer_list(ctx: Context) -> int:
    rows = [
        (c.id, c.name, c.email, c.region, ctx.money(c.balance))
        for c in sorted(ctx.store.customers.values(), key=lambda c: c.id)
    ]
    ctx.print(table(("id", "name", "email", "region", "credit"), rows, right=(4,)))
    return 0


def cmd_customer_credit(ctx: Context) -> int:
    """Grant account credit by hand (goodwill, migration from another system)."""
    customer = ctx.store.customer(ctx.args.customer)
    amount = money.parse_cents(ctx.args.amount)
    posting.post_account_credit(ctx.store.ledger, ctx.store.ids, customer, amount, ctx.today, "account credit")
    customer.balance += amount
    ctx.store.save()
    ctx.print(f"{customer.id} credit {ctx.money(customer.balance)}")
    return 0


# -- plans and subscriptions -------------------------------------------------------------------


def cmd_plans(ctx: Context) -> int:
    rows = [
        (p.code, p.name, p.kind, p.interval, ctx.money(p.price), ctx.money(p.setup_fee) if p.setup_fee else "")
        for p in sorted(ctx.catalog.plans.values(), key=lambda p: (p.kind, p.price))
        if p.active
    ]
    ctx.print(table(("code", "name", "kind", "every", "price", "setup"), rows, right=(4, 5)))
    return 0


def cmd_subscribe(ctx: Context) -> int:
    a = ctx.args
    sub, invoice = subscriptions.subscribe(
        ctx.store, ctx.catalog, ctx.settings, a.customer, a.plan, ctx.today, a.quantity, a.coupon
    )
    ctx.store.save()
    ctx.print(f"{sub.id} {sub.status} until {sub.period_end}")
    if invoice is not None:
        ctx.print(f"invoice {invoice.number} {ctx.money(invoice.total)} due {invoice.due_on}")
    return 0


def cmd_change(ctx: Context) -> int:
    a = ctx.args
    sub = ctx.store.subscription(a.subscription)
    invoice = subscriptions.change_plan(ctx.store, ctx.catalog, ctx.settings, sub, a.plan, ctx.today, a.quantity)
    ctx.store.save()
    if invoice is not None:
        ctx.print(f"invoice {invoice.number} {ctx.money(invoice.total)}")
    else:
        ctx.print(f"credit {ctx.money(ctx.store.customer(sub.customer_id).balance)}")
    return 0


def cmd_addon(ctx: Context) -> int:
    a = ctx.args
    sub = ctx.store.subscription(a.subscription)
    invoice = subscriptions.set_addon(ctx.store, ctx.catalog, ctx.settings, sub, a.addon, a.quantity, ctx.today)
    ctx.store.save()
    if invoice is not None:
        ctx.print(f"invoice {invoice.number} {ctx.money(invoice.total)}")
    return 0


def cmd_cancel(ctx: Context) -> int:
    sub = ctx.store.subscription(ctx.args.subscription)
    subscriptions.cancel(ctx.store, sub, ctx.today, at_period_end=not ctx.args.now)
    ctx.store.save()
    ctx.print(f"{sub.id} {'cancels at ' + str(sub.period_end) if sub.cancel_at_period_end else 'cancelled'}")
    return 0


def cmd_renew(ctx: Context) -> int:
    issued = renewals.renew_due(ctx.store, ctx.catalog, ctx.settings, ctx.today)
    ctx.store.save()
    for invoice in issued:
        ctx.print(f"{invoice.number} {invoice.customer_id} {ctx.money(invoice.total)}")
    ctx.print(f"{len(issued)} invoice(s)")
    return 0


# -- invoices and payments -----------------------------------------------------------------------


def cmd_invoices(ctx: Context) -> int:
    a = ctx.args
    found = [
        i
        for i in ctx.store.invoices.values()
        if (a.customer is None or i.customer_id == a.customer) and (a.status is None or i.status == a.status)
    ]
    rows = [
        (i.number or i.id, i.customer_id, i.status, str(i.due_on or ""), ctx.money(i.total), ctx.money(i.amount_due))
        for i in sorted(found, key=lambda i: (i.issued_on or dt.date.min, i.id))
    ]
    ctx.print(table(("invoice", "customer", "status", "due", "total", "due amount"), rows, right=(4, 5)))
    return 0


def cmd_invoice(ctx: Context) -> int:
    invoice = ctx.store.invoice(ctx.args.invoice)
    rows = [(line.description, ctx.money(line.amount)) for line in invoice.lines]
    ctx.print(table(("line", "amount"), rows, right=(1,)))
    ctx.print()
    ctx.print(key_values(invoices.summary(invoice)))
    return 0


def cmd_void(ctx: Context) -> int:
    invoice = invoices.void(ctx.store, ctx.store.invoice(ctx.args.invoice), ctx.today)
    ctx.store.save()
    ctx.print(f"{invoice.number} void")
    return 0


def cmd_pay(ctx: Context) -> int:
    a = ctx.args
    invoice = ctx.store.invoice(a.invoice)
    amount = money.parse_cents(a.amount)
    payment = payments.record_payment(ctx.store, invoice, amount, ctx.today, a.method, a.reference or "")
    ctx.store.save()
    ctx.print(f"{payment.id} {ctx.money(payment.amount)}; {invoice.number} {invoice.status}, due {ctx.money(invoice.amount_due)}")
    return 0


def cmd_charge(ctx: Context) -> int:
    invoice = ctx.store.invoice(ctx.args.invoice)
    payment = payments.collect(ctx.store, ctx.gateway, invoice, ctx.today)
    ctx.store.save()
    ctx.print(f"{payment.id} {ctx.money(payment.amount)} charged ({payment.reference})")
    return 0


def cmd_refund(ctx: Context) -> int:
    a = ctx.args
    payment = ctx.store.payment(a.payment)
    amount = money.parse_cents(a.amount)
    refund = refunds.refund_payment(ctx.store, ctx.gateway, payment, amount, ctx.today, a.reason or "")
    ctx.store.save()
    ctx.print(f"{refund.id} {ctx.money(refund.amount)} refunded")
    return 0


def cmd_credit_note(ctx: Context) -> int:
    a = ctx.args
    invoice = ctx.store.invoice(a.invoice)
    amount = money.parse_cents(a.amount)
    note = credit_notes.issue(ctx.store, invoice, a.line - 1, amount, ctx.today, a.reason)
    ctx.store.save()
    ctx.print(f"{note.number} {ctx.money(note.total)} (tax {ctx.money(note.tax)})")
    if note.applied:
        ctx.print(f"{invoice.number} {invoice.status}, due {ctx.money(invoice.amount_due)}")
    if note.to_balance:
        ctx.print(f"{ctx.money(note.to_balance)} added to the account credit of {invoice.customer_id}")
    return 0


def cmd_credit_notes(ctx: Context) -> int:
    a = ctx.args
    notes = (
        credit_notes.of_customer(ctx.store, a.customer)
        if a.customer
        else sorted(ctx.store.credit_notes.values(), key=lambda n: (n.issued_on, n.number))
    )
    rows = [
        (n.number, ctx.store.invoice(n.invoice_id).number, n.customer_id, str(n.issued_on), ctx.money(n.total), n.reason)
        for n in notes
    ]
    ctx.print(table(("credit note", "invoice", "customer", "issued", "total", "reason"), rows, right=(4,)))
    return 0


def cmd_dunning(ctx: Context) -> int:
    actions = dunning.run(ctx.store, ctx.gateway, ctx.today, ctx.settings)
    ctx.store.save()
    for action in actions:
        ctx.print(f"{action.invoice_id} {action.action} {action.detail}".rstrip())
    ctx.print(f"{len(actions)} invoice(s) processed")
    return 0


# -- reports ---------------------------------------------------------------------------------------


def cmd_report(ctx: Context) -> int:
    kind = ctx.args.kind
    if kind == "aging":
        rows = aging.aging(ctx.store, ctx.today)
        body = [(r.customer_id, *(ctx.money(r.buckets[b]) for b in aging.BUCKETS), ctx.money(r.total)) for r in rows]
        totals = aging.totals(rows)
        body.append(("total", *(ctx.money(totals[b]) for b in aging.BUCKETS), ctx.money(money.sum_money(totals.values()))))
        ctx.print(table(("customer", *aging.BUCKETS, "total"), body, right=range(1, len(aging.BUCKETS) + 2)))
    elif kind == "tax":
        lines = taxreport.tax_lines(ctx.store.ledger, ctx.today)
        if not lines:
            ctx.print("no tax to remit")
            return 0
        body = [(line.region, f"{line.rate:g}%", ctx.money(line.collected)) for line in lines]
        body.append(("total", "", ctx.money(taxreport.total_due(lines))))
        ctx.print(table(("region", "rate", "collected"), body, right=(2,)))
    elif kind == "mrr":
        by_plan = mrr.mrr_by_plan(ctx.store, ctx.catalog)
        body = [(code, ctx.money(value)) for code, value in by_plan.items()]
        body.append(("total", ctx.money(mrr.mrr(ctx.store, ctx.catalog))))
        ctx.print(table(("plan", "mrr"), body, right=(1,)))
    else:  # revenue
        ledger = ctx.store.ledger
        revenue = {account: -value for account, value in ledger.balances("revenue").items()}
        body = [(account, ctx.money(value)) for account, value in revenue.items()]
        gross = sum(revenue.values())
        discounts = ledger.balance("discounts")
        refunded = ledger.balance("refunds")
        body.append(("discounts", ctx.money(-discounts)))
        body.append(("refunds", ctx.money(-refunded)))
        body.append(("net revenue", ctx.money(gross - discounts - refunded)))
        ctx.print(table(("account", "amount"), body, right=(1,)))
    return 0


def cmd_export(ctx: Context) -> int:
    a = ctx.args
    invoices_ = list(ctx.store.invoices.values())
    text = export.to_csv(invoices_) if a.format == "csv" else export.to_json(invoices_) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        ctx.print(f"wrote {a.out}")
    else:
        ctx.out.write(text)
    return 0


def cmd_ledger_balances(ctx: Context) -> int:
    """Balances with their side: Dr for a debit balance, Cr for a credit balance."""
    balances = ctx.store.ledger.balances(ctx.args.prefix or "")
    rows = []
    for account, cents in balances.items():
        side = "Dr" if cents > 0 else "Cr" if cents < 0 else ""
        normal = "Dr" if gl.account_type(account) in gl.DEBIT_NORMAL else "Cr"
        rows.append((account, ctx.money(abs(cents)), side, "" if side in ("", normal) else "!"))
    ctx.print(table(("account", "balance", "side", ""), rows, right=(1,)))
    return 0


def cmd_ledger_lock(ctx: Context) -> int:
    before = clock_mod.parse_date(ctx.args.before)
    ctx.store.ledger.lock(before)
    ctx.store.save()
    ctx.print(f"ledger locked before {before}")
    return 0


# -- wiring ------------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="paystream", description="Subscription billing.")
    parser.add_argument("--data", default=os.environ.get("PAYSTREAM_DATA", DEFAULT_DATA), help="data file")
    parser.add_argument("--config", help="settings file (JSON)")
    parser.add_argument("--today", help="act as if today were this date (YYYY-MM-DD)")
    sub = parser.add_subparsers(dest="command", required=True)

    customer = sub.add_parser("customer", help="manage customers").add_subparsers(dest="action", required=True)
    p = customer.add_parser("add", help="add a customer")
    p.add_argument("name")
    p.add_argument("email")
    p.add_argument("--region", required=True)
    p.add_argument("--card", help="gateway customer reference")
    p.set_defaults(func=cmd_customer_add)
    customer.add_parser("list", help="list customers").set_defaults(func=cmd_customer_list)
    p = customer.add_parser("credit", help="grant account credit, e.g. 25.00")
    p.add_argument("customer")
    p.add_argument("amount")
    p.set_defaults(func=cmd_customer_credit)

    sub.add_parser("plans", help="list plans and add-ons").set_defaults(func=cmd_plans)

    p = sub.add_parser("subscribe", help="subscribe a customer to a plan")
    p.add_argument("customer")
    p.add_argument("plan")
    p.add_argument("--quantity", type=int, default=1)
    p.add_argument("--coupon")
    p.set_defaults(func=cmd_subscribe)

    p = sub.add_parser("change", help="change the plan or quantity of a subscription")
    p.add_argument("subscription")
    p.add_argument("plan")
    p.add_argument("--quantity", type=int)
    p.set_defaults(func=cmd_change)

    p = sub.add_parser("addon", help="set the quantity of an add-on (0 removes it)")
    p.add_argument("subscription")
    p.add_argument("addon")
    p.add_argument("quantity", type=int)
    p.set_defaults(func=cmd_addon)

    p = sub.add_parser("cancel", help="cancel a subscription at the end of its period")
    p.add_argument("subscription")
    p.add_argument("--now", action="store_true", help="cancel immediately")
    p.set_defaults(func=cmd_cancel)

    sub.add_parser("renew", help="renew subscriptions whose period ended").set_defaults(func=cmd_renew)

    p = sub.add_parser("invoices", help="list invoices")
    p.add_argument("--customer")
    p.add_argument("--status")
    p.set_defaults(func=cmd_invoices)

    p = sub.add_parser("invoice", help="show an invoice")
    p.add_argument("invoice")
    p.set_defaults(func=cmd_invoice)

    p = sub.add_parser("void", help="void an unpaid invoice")
    p.add_argument("invoice")
    p.set_defaults(func=cmd_void)

    p = sub.add_parser("pay", help="record a payment, e.g. pay 2024-000001 29.00")
    p.add_argument("invoice")
    p.add_argument("amount")
    p.add_argument("--method", default="bank", choices=("card", "bank"))
    p.add_argument("--reference")
    p.set_defaults(func=cmd_pay)

    p = sub.add_parser("charge", help="charge the card on file for an invoice")
    p.add_argument("invoice")
    p.set_defaults(func=cmd_charge)

    p = sub.add_parser("refund", help="refund (part of) a payment")
    p.add_argument("payment")
    p.add_argument("amount")
    p.add_argument("--reason")
    p.set_defaults(func=cmd_refund)

    p = sub.add_parser("credit-note", help="credit part of an invoice line, e.g. credit-note 2024-000001 10.00")
    p.add_argument("invoice")
    p.add_argument("amount", help="amount before tax")
    p.add_argument("--line", type=int, default=1, help="invoice line, counted from 1 (default 1)")
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_credit_note)

    p = sub.add_parser("credit-notes", help="list credit notes")
    p.add_argument("--customer")
    p.set_defaults(func=cmd_credit_notes)

    sub.add_parser("dunning", help="retry past-due invoices").set_defaults(func=cmd_dunning)

    p = sub.add_parser("report", help="finance reports")
    p.add_argument("kind", choices=("aging", "tax", "mrr", "revenue"))
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("export", help="export invoices")
    p.add_argument("format", choices=("csv", "json"))
    p.add_argument("--out")
    p.set_defaults(func=cmd_export)

    ledger = sub.add_parser("ledger", help="ledger").add_subparsers(dest="action", required=True)
    p = ledger.add_parser("balances", help="account balances")
    p.add_argument("--prefix")
    p.set_defaults(func=cmd_ledger_balances)
    p = ledger.add_parser("lock", help="refuse entries dated before DATE")
    p.add_argument("before")
    p.set_defaults(func=cmd_ledger_lock)
    return parser


def main(
    argv: Sequence[str] | None = None,
    clock=None,
    gateway: GatewayClient | None = None,
    out: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    try:
        ctx = Context(args, clock or clock_mod.SystemClock(), gateway, out or sys.stdout)
        return args.func(ctx)
    except (PaystreamError, ValidationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
