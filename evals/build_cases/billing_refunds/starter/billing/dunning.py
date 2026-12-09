"""Dunning: which invoices get a payment reminder.

An invoice is overdue when it is ``open``, its due date plus the grace period is before
``as_of`` and something is still owed (``total - amount_paid``). Reminders are e-mailed by the
notifier from this list, so a false positive means chasing a customer who owes nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .clock import require_aware
from .models import InvoiceStatus


@dataclass(frozen=True)
class OverdueInvoice:
    invoice_id: str
    customer_id: str
    days_overdue: int
    balance_due_cents: int
    currency: str


def overdue_invoices(svc, as_of: datetime, *, grace_days: int = 0) -> list[OverdueInvoice]:
    as_of = require_aware(as_of, "as_of")
    out = []
    with svc.store.lock:
        for invoice in svc.store.invoices.values():
            if invoice.status != InvoiceStatus.OPEN or invoice.due_at is None:
                continue
            owed = invoice.total_cents - invoice.amount_paid_cents
            deadline = invoice.due_at + timedelta(days=grace_days)
            if owed <= 0 or deadline >= as_of:
                continue
            out.append(
                OverdueInvoice(
                    invoice_id=invoice.invoice_id,
                    customer_id=invoice.customer_id,
                    days_overdue=(as_of - invoice.due_at).days,
                    balance_due_cents=owed,
                    currency=invoice.currency,
                )
            )
    return sorted(out, key=lambda o: (-o.days_overdue, o.invoice_id))
