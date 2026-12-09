"""Shared fixtures for the test-suite."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from billing import BillingService, FrozenClock

T0 = datetime(2031, 3, 2, 9, 0, tzinfo=timezone.utc)

STANDARD_LINES = [
    {"product": "pro", "description": "Pro plan", "quantity": 3, "unit_price_cents": 3333, "tax_code": "standard"},
    {"product": "book", "description": "Handbook", "quantity": 1, "unit_price_cents": 1999, "tax_code": "books"},
    {"product": "setup", "description": "Onboarding", "quantity": 1, "unit_price_cents": 4999, "tax_code": "reduced"},
]


@dataclass
class World:
    svc: BillingService
    clock: FrozenClock
    customer_id: str


def world(currency: str = "USD") -> World:
    clock = FrozenClock(T0)
    svc = BillingService(clock=clock)
    customer = svc.create_customer("Acme Corp", "ap@acme.test", currency=currency)
    return World(svc, clock, customer.customer_id)


def issued_invoice(w: World, lines=None, *, due_days: int = 30):
    invoice = w.svc.create_invoice(w.customer_id, lines if lines is not None else STANDARD_LINES, due_days=due_days)
    return w.svc.issue_invoice(invoice.invoice_id)


def paid_invoice(w: World, lines=None, *, key: str = "pay-1"):
    invoice = issued_invoice(w, lines)
    w.svc.record_payment(invoice.invoice_id, invoice.total_cents, currency=invoice.currency, idempotency_key=key)
    return w.svc.get_invoice(invoice.invoice_id)
