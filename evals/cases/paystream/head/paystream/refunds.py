"""Money going out: refunds of payments.

A card payment is refunded through the gateway; a bank payment is refunded by finance outside
the system and only recorded here. Payments made from account credit cannot be refunded in cash.
A refund does not reopen the invoice: the invoice stays paid and the refund is booked against the
``refunds`` contra-revenue account. Amounts are cents. To give money back as account credit
instead of cash, issue a credit note (credit_notes.py); refunds and credit notes together give
back at most the invoice total.
"""

from __future__ import annotations

import datetime as dt

from paystream import credit_notes, events, money, posting
from paystream.errors import InvalidAmount, StateError, ValidationError
from paystream.gateway import GatewayClient
from paystream.models import Payment, Refund
from paystream.store import Store


def refundable(payment: Payment) -> int:
    return payment.amount - payment.refunded


def refund_payment(
    store: Store,
    gateway: GatewayClient,
    payment: Payment,
    amount: int,
    on: dt.date,
    reason: str = "",
) -> Refund:
    if amount <= 0:
        raise InvalidAmount(f"a refund must be positive, got {amount}")
    if payment.method == "balance":
        raise StateError(f"payment {payment.id} was made from account credit and cannot be refunded")
    if amount > refundable(payment):
        raise ValidationError(
            f"payment {payment.id} has {money.format_money(refundable(payment))} left to refund"
        )
    invoice = store.invoice(payment.invoice_id)
    if amount > credit_notes.creditable(store, invoice):
        raise ValidationError(
            f"invoice {invoice.id} has {money.format_money(max(credit_notes.creditable(store, invoice), 0))}"
            " left to give back"
        )
    gateway_ref = ""
    if payment.method == "card":
        gateway_ref = gateway.refund(payment.reference, amount)
    refund = Refund(store.ids.next("refund"), payment.id, amount, on, reason, gateway_ref)
    posting.post_refund(store.ledger, store.ids, refund, payment)
    payment.refunded += refund.amount
    store.add_refund(refund)
    events.record(store, on, "payment.refunded", payment=payment.id, refund=refund.id, amount=refund.amount)
    return refund
