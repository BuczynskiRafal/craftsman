"""Building, finalizing and voiding invoices.

An invoice starts as a draft. ``compute_totals`` fills in subtotal, discount, tax and total;
``finalize`` numbers it, sets the due date, posts it to the ledger and opens it. An open invoice
that nobody has paid can be voided, which posts the reverse entry.

Totals: ``subtotal`` is the sum of the lines, ``discount`` comes from the coupon, ``tax`` is
computed on the taxable lines after their share of the discount, rounded once, and
``total = subtotal - discount + tax``.
"""

from __future__ import annotations

import datetime as dt
from typing import Iterable

from paystream import coupons, events, money, posting, tax
from paystream.catalog import Catalog
from paystream.coupons import Coupon
from paystream.errors import StateError, ValidationError
from paystream.models import Invoice, InvoiceLine, Plan, Subscription
from paystream.periods import Period
from paystream.store import Store


def plan_line(plan: Plan, quantity: int, period: Period) -> InvoiceLine:
    kind = "plan" if plan.kind == "base" else "addon"
    return InvoiceLine(
        description=f"{plan.name} x {quantity} ({period.start} to {period.end})",
        amount=money.round_money(plan.price * quantity),
        kind=kind,
        plan_code=plan.code,
        quantity=quantity,
        unit_price=plan.price,
        period_start=period.start,
        period_end=period.end,
    )


def setup_line(plan: Plan) -> InvoiceLine:
    return InvoiceLine(
        description=f"Setup fee for {plan.name}",
        amount=plan.setup_fee,
        kind="setup",
        plan_code=plan.code,
        unit_price=plan.setup_fee,
    )


def subscription_lines(catalog: Catalog, sub: Subscription, period: Period) -> list[InvoiceLine]:
    """The base plan line followed by one line per add-on, in add-on code order."""
    lines = [plan_line(catalog.plan(sub.plan_code), sub.quantity, period)]
    for code in sorted(sub.addons):
        quantity = sub.addons[code]
        if quantity:
            lines.append(plan_line(catalog.plan(code), quantity, period))
    return lines


def taxable_amount(invoice: Invoice) -> float:
    """Taxable lines after their share of the discount.

    The discount is split over the lines in proportion to their (positive) amounts with
    ``money.allocate``, so the shares add up to the discount exactly.
    """
    weights = [max(line.amount, 0.0) for line in invoice.lines]
    shares = money.allocate(invoice.discount, weights) if invoice.discount else [0.0] * len(weights)
    return money.sum_money(
        line.amount - share for line, share in zip(invoice.lines, shares) if line.taxable
    )


def compute_totals(invoice: Invoice, coupon: Coupon | None = None) -> Invoice:
    invoice.subtotal = money.sum_money(line.amount for line in invoice.lines)
    invoice.discount = coupons.discount_for(coupon, invoice.subtotal)
    invoice.coupon_code = coupon.code if coupon is not None and invoice.discount else None
    invoice.tax_rate = tax.rate_for(invoice.tax_region)
    invoice.tax = tax.tax_on(taxable_amount(invoice), invoice.tax_rate)
    invoice.total = money.round_money(invoice.subtotal - invoice.discount + invoice.tax)
    return invoice


def new_invoice(
    store: Store, customer_id: str, subscription_id: str | None, lines: Iterable[InvoiceLine]
) -> Invoice:
    customer = store.customer(customer_id)
    invoice = Invoice(
        id=store.ids.next("invoice"),
        customer_id=customer.id,
        subscription_id=subscription_id,
        currency=customer.currency,
        lines=list(lines),
        tax_region=customer.region,
    )
    if not invoice.lines:
        raise ValidationError("an invoice needs at least one line")
    return store.add_invoice(invoice)


def build_renewal(store: Store, catalog: Catalog, sub: Subscription, period: Period) -> Invoice:
    """The draft invoice for ``period`` of ``sub``, with its coupon if it still applies."""
    invoice = new_invoice(store, sub.customer_id, sub.id, subscription_lines(catalog, sub, period))
    coupon = None
    if sub.coupon_code:
        candidate = catalog.coupon(sub.coupon_code)
        if coupons.applies(candidate, sub.coupon_uses):
            coupon = candidate
    compute_totals(invoice, coupon)
    if invoice.coupon_code:
        sub.coupon_uses += 1
    return invoice


def finalize(store: Store, invoice: Invoice, on: dt.date, due_days: int) -> Invoice:
    """Number, date, post and open ``invoice``. A zero invoice is paid right away."""
    if invoice.status != "draft":
        raise StateError(f"invoice {invoice.id} is {invoice.status}, not draft")
    if invoice.total < 0:
        raise ValidationError(f"invoice {invoice.id} has a negative total")
    invoice.number = store.ids.invoice_number(on.year)
    invoice.issued_on = on
    invoice.due_on = on + dt.timedelta(days=due_days)
    posting.post_invoice(store.ledger, store.ids, invoice, on)
    invoice.status = "paid" if money.is_zero(invoice.total) else "open"
    events.record(store, on, "invoice.finalized", invoice=invoice.id, total=invoice.total)
    return invoice


def void(store: Store, invoice: Invoice, on: dt.date) -> Invoice:
    if invoice.status != "open":
        raise StateError(f"invoice {invoice.id} is {invoice.status}; only open invoices can be voided")
    if invoice.paid:
        raise StateError(f"invoice {invoice.id} has payments; refund them first")
    posting.post_void(store.ledger, store.ids, invoice, on)
    invoice.status = "void"
    events.record(store, on, "invoice.voided", invoice=invoice.id)
    return invoice


def summary(invoice: Invoice) -> list[tuple[str, str]]:
    """Label/value pairs for ``invoice show``."""
    cur = invoice.currency
    pairs = [
        ("number", invoice.number or "(draft)"),
        ("status", invoice.status),
        ("customer", invoice.customer_id),
        ("issued", str(invoice.issued_on or "")),
        ("due", str(invoice.due_on or "")),
        ("subtotal", money.format_money(invoice.subtotal, cur)),
    ]
    if invoice.discount:
        pairs.append((f"discount ({invoice.coupon_code})", "-" + money.format_money(invoice.discount, cur)))
    pairs.append((f"tax {invoice.tax_region} {invoice.tax_rate:g}%", money.format_money(invoice.tax, cur)))
    pairs.append(("total", money.format_money(invoice.total, cur)))
    pairs.append(("paid", money.format_money(invoice.paid, cur)))
    pairs.append(("amount due", money.format_money(invoice.amount_due, cur)))
    return pairs
