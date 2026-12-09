"""Renewals: move subscriptions whose period has ended into the next period and invoice it.

``renew_due`` is run once a day. A subscription whose period ends on or before that day is
renewed (or cancelled, when it was cancelled at period end). A trial that ends converts to a paid
period that starts on the day the trial ended. Account credit is applied to each new invoice.
"""

from __future__ import annotations

import datetime as dt

from paystream import events, invoices, payments
from paystream.catalog import Catalog
from paystream.config import Settings
from paystream.models import Invoice, Subscription
from paystream.periods import Period, next_period, period_starting
from paystream.store import Store


def _next(sub: Subscription, interval: str) -> Period:
    current = Period(sub.period_start, sub.period_end)
    if sub.status == "trialing":
        return period_starting(current.end, interval)
    return next_period(current, interval, sub.anchor_day)


def renew_due(store: Store, catalog: Catalog, settings: Settings, on: dt.date) -> list[Invoice]:
    issued = []
    for sub in sorted(store.subscriptions.values(), key=lambda s: s.id):
        if sub.status not in ("trialing", "active", "past_due") or sub.period_end > on:
            continue
        if sub.cancel_at_period_end:
            sub.status = "cancelled"
            sub.cancelled_on = sub.period_end
            events.record(store, on, "subscription.cancelled", subscription=sub.id, at_period_end=True)
            continue
        plan = catalog.plan(sub.plan_code)
        period = _next(sub, plan.interval)
        if sub.status == "trialing":
            sub.status = "active"
            sub.anchor_day = period.start.day
        sub.period_start, sub.period_end = period.start, period.end
        invoice = invoices.build_renewal(store, catalog, sub, period)
        invoices.finalize(store, invoice, on, settings.invoice_due_days)
        payments.apply_customer_balance(store, invoice, on)
        events.record(store, on, "subscription.renewed", subscription=sub.id, invoice=invoice.id)
        issued.append(invoice)
    return issued
