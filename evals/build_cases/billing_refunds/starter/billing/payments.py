"""Payments against issued invoices.

A payment moves money in: debit ``cash``, credit ``receivable``. Partial payments are fine;
paying more than the balance due is rejected. ``idempotency_key`` follows ``idempotency.py``
(the gateway client retries).
"""

from __future__ import annotations

from .currency import require_same
from .errors import ValidationError
from .idempotency import fingerprint, scope_for
from .ids import next_id
from .models import InvoiceStatus, Payment, Posting
from .money import require_positive_cents
from .normalize import normalize_key, normalize_text
from .txn import mutating

METHODS = ("card", "transfer", "cash")


class PaymentsMixin:
    @mutating(subject="invoice_id")
    def record_payment(
        self,
        invoice_id: str,
        amount_cents: int,
        *,
        currency: str,
        idempotency_key: str,
        method: str = "card",
    ) -> Payment:
        invoice = self.store.get_invoice(invoice_id)
        key = normalize_key(idempotency_key)
        amount = require_positive_cents(amount_cents)
        method = normalize_text(method, "method", max_len=20).lower()
        if method not in METHODS:
            raise ValidationError(f"unknown payment method {method!r}")
        currency = require_same(invoice.currency, currency)

        scope = scope_for("payment", invoice.customer_id)
        request = fingerprint(invoice_id=invoice.invoice_id, amount_cents=amount, currency=currency, method=method)
        earlier = self.idempotency.lookup(scope, key, request)
        if earlier is not None:
            return self.store.get_payment(earlier)

        if invoice.status != InvoiceStatus.OPEN:
            raise ValidationError(f"cannot pay a {invoice.status} invoice")
        if amount > invoice.balance_due_cents:
            raise ValidationError(f"payment of {amount} exceeds the balance due {invoice.balance_due_cents}")

        now = self.clock.now()
        payment = Payment(
            payment_id=next_id(self.store, "pay"),
            invoice_id=invoice.invoice_id,
            customer_id=invoice.customer_id,
            amount_cents=amount,
            currency=currency,
            method=method,
            idempotency_key=key,
            received_at=now,
        )
        self.ledger.post(
            "payment",
            at=now,
            currency=currency,
            postings=[Posting("cash", debit_cents=amount), Posting("receivable", credit_cents=amount)],
            invoice_id=invoice.invoice_id,
            customer_id=invoice.customer_id,
            memo=payment.payment_id,
        )
        self.store.payments[payment.payment_id] = payment
        invoice.amount_paid_cents += amount
        if invoice.balance_due_cents == 0:
            invoice.status = InvoiceStatus.PAID
        self.idempotency.remember(scope, key, request, payment.payment_id, now)
        return payment

    def get_payment(self, payment_id: str) -> Payment:
        return self.store.get_payment(payment_id)

    def list_payments(self, invoice_id: str) -> list[Payment]:
        self.store.get_invoice(invoice_id)
        return sorted(self.store.payments_for(invoice_id), key=lambda p: p.payment_id)
