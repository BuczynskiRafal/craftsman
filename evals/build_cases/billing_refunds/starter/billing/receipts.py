"""Cash-basis view of payments: which part of each payment paid for which product and tax.

Customers on the cash-basis VAT scheme owe tax when the money arrives, not when the invoice
is issued. :func:`payment_splits` splits every payment on an invoice over the invoice's parts
(the net amount and the tax of each line) and :func:`cash_basis_tax` sums the tax parts of the
payments received in a period per tax code (``python -m billing cash-tax``).

Splitting follows ``money.py``: each payment is allocated against what is still unpaid on
each part, not against the invoice's original figures, so the payment that settles the
invoice clears every part exactly and the parts of all its payments add up to the line
amounts (the cash-basis return must agree with the accrual figures once an invoice is paid).

Read-only: takes ``store.lock`` while it reads, never writes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .clock import require_aware
from .currency import normalize_currency
from .models import Invoice
from .money import allocate


@dataclass(frozen=True)
class PaymentSplit:
    payment_id: str
    invoice_id: str
    received_at: datetime
    amount_cents: int
    revenue: dict[str, int] = field(default_factory=dict)  # product -> cents
    tax: dict[str, int] = field(default_factory=dict)  # tax code -> cents


def _parts(invoice: Invoice) -> list[tuple[str, str, int]]:
    """``(kind, name, cents)`` for the net and the tax of every line, in line order."""
    parts = []
    for line in invoice.lines:
        parts.append(("revenue", line.product, line.net_cents))
        parts.append(("tax", line.tax_code, line.tax_cents))
    return parts


def payment_splits(svc, invoice_id: str) -> list[PaymentSplit]:
    """Every payment on the invoice, oldest first, split over the invoice's parts."""
    with svc.store.lock:
        invoice = svc.store.get_invoice(invoice_id)
        payments = sorted(svc.store.payments_for(invoice.invoice_id), key=lambda p: p.payment_id)
        parts = _parts(invoice)
        unpaid = [cents for _, _, cents in parts]
        splits = []
        for payment in payments:
            pieces = allocate(payment.amount_cents, unpaid)
            unpaid = [left - piece for left, piece in zip(unpaid, pieces)]
            revenue: dict[str, int] = {}
            tax: dict[str, int] = {}
            for (kind, name, _), piece in zip(parts, pieces):
                target = revenue if kind == "revenue" else tax
                target[name] = target.get(name, 0) + piece
            splits.append(
                PaymentSplit(
                    payment_id=payment.payment_id,
                    invoice_id=invoice.invoice_id,
                    received_at=payment.received_at,
                    amount_cents=payment.amount_cents,
                    revenue=revenue,
                    tax=tax,
                )
            )
    return splits


def cash_basis_tax(svc, start: datetime, end: datetime, *, currency: str = "USD") -> dict[str, int]:
    """Tax received per tax code in ``[start, end)`` (cash-basis VAT return)."""
    start = require_aware(start, "start")
    end = require_aware(end, "end")
    currency = normalize_currency(currency)
    totals: dict[str, int] = {}
    with svc.store.lock:
        invoice_ids = sorted({p.invoice_id for p in svc.store.payments.values() if p.currency == currency})
        for invoice_id in invoice_ids:
            for split in payment_splits(svc, invoice_id):
                if start <= split.received_at < end:
                    for code, cents in split.tax.items():
                        totals[code] = totals.get(code, 0) + cents
    return dict(sorted(totals.items()))
