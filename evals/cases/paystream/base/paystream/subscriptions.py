"""Subscription lifecycle: subscribe, change plan or quantity, add-ons, cancel.

A plan with trial days starts in ``trialing`` without an invoice; the first invoice is issued when
the trial ends (see renewals.py). Other plans are invoiced at once for their first period, plus
the plan's setup fee. Changes in the middle of a period are prorated (proration.py): an increase
is invoiced at once, a decrease becomes account credit.
"""

from __future__ import annotations

import datetime as dt

from paystream import coupons, events, invoices, money, payments, posting, proration
from paystream.catalog import Catalog
from paystream.config import Settings
from paystream.errors import StateError, ValidationError
from paystream.models import Invoice, InvoiceLine, Subscription
from paystream.periods import Period, period_starting
from paystream.store import Store
from paystream.validation import quantity as check_quantity

LIVE = ("trialing", "active", "past_due")


def subscribe(
    store: Store,
    catalog: Catalog,
    settings: Settings,
    customer_id: str,
    plan_code: str,
    on: dt.date,
    quantity: int = 1,
    coupon_code: str | None = None,
) -> tuple[Subscription, Invoice | None]:
    customer = store.customer(customer_id)
    plan = catalog.plan(plan_code)
    if plan.kind != "base" or not plan.active:
        raise ValidationError(f"{plan_code} is not a plan you can subscribe to")
    check_quantity(quantity)
    coupon = None
    if coupon_code:
        coupon = catalog.coupon(coupon_code)
        coupons.check_redeemable(coupon, on, store.redemptions.get(coupon.code, 0))
    if plan.trial_days:
        period = Period(on, on + dt.timedelta(days=plan.trial_days))
        status = "trialing"
    else:
        period = period_starting(on, plan.interval)
        status = "active"
    sub = Subscription(
        id=store.ids.next("subscription"),
        customer_id=customer.id,
        plan_code=plan.code,
        status=status,
        period_start=period.start,
        period_end=period.end,
        quantity=quantity,
        coupon_code=coupon.code if coupon else None,
        anchor_day=on.day,
        created_on=on,
    )
    store.add_subscription(sub)
    if coupon:
        store.redemptions[coupon.code] = store.redemptions.get(coupon.code, 0) + 1
    events.record(store, on, "subscription.created", subscription=sub.id, plan=plan.code)
    if status == "trialing":
        return sub, None
    lines = invoices.subscription_lines(catalog, sub, period)
    if plan.setup_fee:
        lines.append(invoices.setup_line(plan))
    invoice = invoices.new_invoice(store, customer.id, sub.id, lines)
    invoices.compute_totals(invoice, coupon)
    if invoice.coupon_code:
        sub.coupon_uses += 1
    invoices.finalize(store, invoice, on, settings.invoice_due_days)
    payments.apply_customer_balance(store, invoice, on)
    return sub, invoice


def _live(sub: Subscription) -> None:
    if sub.status not in LIVE:
        raise StateError(f"subscription {sub.id} is {sub.status}")


def _settle_change(
    store: Store, settings: Settings, sub: Subscription, lines: list[InvoiceLine], on: dt.date, memo: str
) -> Invoice | None:
    """Invoice a positive change, credit a negative one. Returns the invoice, if any."""
    net = proration.net_change(lines)
    if net > 0:
        invoice = invoices.new_invoice(store, sub.customer_id, sub.id, lines)
        invoices.compute_totals(invoice)
        invoices.finalize(store, invoice, on, settings.invoice_due_days)
        payments.apply_customer_balance(store, invoice, on)
        return invoice
    if net < 0:
        customer = store.customer(sub.customer_id)
        posting.post_account_credit(store.ledger, store.ids, customer, -net, on, memo)
        customer.balance = money.round_money(customer.balance - net)
    return None


def change_plan(
    store: Store,
    catalog: Catalog,
    settings: Settings,
    sub: Subscription,
    plan_code: str,
    on: dt.date,
    quantity: int | None = None,
) -> Invoice | None:
    """Move ``sub`` to ``plan_code`` (and ``quantity``) from ``on``, prorating the difference."""
    _live(sub)
    old_plan = catalog.plan(sub.plan_code)
    new_plan = catalog.plan(plan_code)
    if new_plan.kind != "base" or not new_plan.active:
        raise ValidationError(f"{plan_code} is not a plan you can subscribe to")
    new_quantity = check_quantity(quantity if quantity is not None else sub.quantity)
    if new_plan.interval != old_plan.interval:
        raise ValidationError("changing between monthly and yearly plans takes effect at renewal")
    if new_plan.code == old_plan.code and new_quantity == sub.quantity:
        raise ValidationError("nothing to change")
    invoice = None
    if sub.status != "trialing":
        period = Period(sub.period_start, sub.period_end)
        lines = proration.change_lines(old_plan, sub.quantity, new_plan, new_quantity, period, on)
        invoice = _settle_change(store, settings, sub, lines, on, f"downgrade of {sub.id}")
    sub.plan_code = new_plan.code
    sub.quantity = new_quantity
    events.record(store, on, "subscription.changed", subscription=sub.id, plan=new_plan.code, quantity=new_quantity)
    return invoice


def set_addon(
    store: Store,
    catalog: Catalog,
    settings: Settings,
    sub: Subscription,
    addon_code: str,
    quantity: int,
    on: dt.date,
) -> Invoice | None:
    """Set the quantity of an add-on (0 removes it), prorating the difference."""
    _live(sub)
    addon = catalog.plan(addon_code)
    if addon.kind != "addon":
        raise ValidationError(f"{addon_code} is not an add-on")
    if quantity < 0:
        raise ValidationError("quantity must not be negative")
    old_quantity = sub.addons.get(addon.code, 0)
    if quantity == old_quantity:
        raise ValidationError("nothing to change")
    invoice = None
    if sub.status != "trialing":
        period = Period(sub.period_start, sub.period_end)
        lines = proration.change_lines(addon, old_quantity, addon, quantity, period, on)
        for line in lines:
            line.kind = "addon"
        invoice = _settle_change(store, settings, sub, lines, on, f"add-on change of {sub.id}")
    if quantity:
        sub.addons[addon.code] = quantity
    else:
        sub.addons.pop(addon.code, None)
    events.record(store, on, "subscription.changed", subscription=sub.id, addon=addon.code, quantity=quantity)
    return invoice


def cancel(store: Store, sub: Subscription, on: dt.date, at_period_end: bool = True) -> Subscription:
    """Cancel ``sub``; by default it keeps running until the end of the paid period."""
    _live(sub)
    if at_period_end and sub.status != "trialing":
        sub.cancel_at_period_end = True
    else:
        sub.status = "cancelled"
        sub.cancelled_on = on
    events.record(store, on, "subscription.cancelled", subscription=sub.id, at_period_end=at_period_end)
    return sub
