"""Accounts-receivable aging: what customers owe, by how long it is overdue.

Used by finance at month end. An invoice is ``current`` until its due date and then falls into
the 1-30, 31-60, 61-90 or 90+ days bucket. Only open invoices count.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from paystream import money
from paystream.store import Store

BUCKETS = ("current", "1-30", "31-60", "61-90", "90+")


def bucket_for(days_overdue: int) -> str:
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "1-30"
    if days_overdue <= 60:
        return "31-60"
    if days_overdue <= 90:
        return "61-90"
    return "90+"


@dataclass
class AgingRow:
    customer_id: str
    buckets: dict[str, float] = field(default_factory=lambda: {b: 0 for b in BUCKETS})

    @property
    def total(self) -> float:
        return money.sum_money(self.buckets.values())


def aging(store: Store, on: dt.date) -> list[AgingRow]:
    """One row per customer with open invoices, sorted by customer id."""
    rows: dict[str, AgingRow] = {}
    for invoice in store.open_invoices():
        due = invoice.due_on or invoice.issued_on or on
        bucket = bucket_for((on - due).days)
        row = rows.setdefault(invoice.customer_id, AgingRow(invoice.customer_id))
        row.buckets[bucket] = money.sum_money([row.buckets[bucket], invoice.amount_due])
    return [rows[k] for k in sorted(rows)]


def totals(rows: list[AgingRow]) -> dict[str, float]:
    return {b: money.sum_money(r.buckets[b] for r in rows) for b in BUCKETS}
