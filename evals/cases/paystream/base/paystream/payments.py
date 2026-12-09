"""Money coming in: payments on invoices, account credit, and card charges.

A payment never exceeds what the invoice still owes; whatever is paid on top becomes account
credit of the customer (``Customer.balance``), which later invoices use up first.
"""

from __future__ import annotations

import datetime as dt

from paystream import events, money, posting
from paystream.errors import InvalidAmount, StateError, ValidationError
from paystream.gateway import GatewayClient
from paystream.models import PAYMENT_METHODS, Invoice, Payment
from paystream.store import Store


def record_payment(
    store: Store,
    invoice: Invoice,
    amount: float,
    on: dt.date,
    method: str = "card",
    reference: str = "",
) -> Payment:
    """Record ``amount`` received for ``invoice``; the excess becomes account credit."""
    if invoice.status != "open":
        raise StateError(f"invoice {invoice.id} is {invoice.status}, not open")
    if method not in PAYMENT_METHODS:
        raise ValidationError(f"unknown payment method {method!r}")
    if amount <= 0:
        raise InvalidAmount(f"a payment must be positive, got {amount}")
    applied = min(money.round_money(amount), invoice.amount_due)
    overpaid = money.round_money(amount - applied)
    payment = Payment(store.ids.next("payment"), invoice.id, invoice.customer_id, applied, on, method, reference)
    posting.post_payment(store.ledger, store.ids, payment, overpaid)
    invoice.paid = money.round_money(invoice.paid + applied)
    if overpaid:
        customer = store.customer(invoice.customer_id)
        customer.balance = money.round_money(customer.balance + overpaid)
    if money.is_zero(invoice.amount_due):
        invoice.status = "paid"
    store.add_payment(payment)
    events.record(store, on, "payment.received", payment=payment.id, invoice=invoice.id, amount=applied)
    return payment


def apply_customer_balance(store: Store, invoice: Invoice, on: dt.date) -> Payment | None:
    """Pay ``invoice`` from the customer's account credit, as far as it goes."""
    customer = store.customer(invoice.customer_id)
    if invoice.status != "open" or customer.balance <= 0 or invoice.amount_due <= 0:
        return None
    amount = min(customer.balance, invoice.amount_due)
    customer.balance = money.round_money(customer.balance - amount)
    return record_payment(store, invoice, amount, on, method="balance")


def collect(store: Store, gateway: GatewayClient, invoice: Invoice, on: dt.date) -> Payment:
    """Charge the customer's card for what ``invoice`` still owes and record the payment.

    Raises PaymentDeclined (nothing is recorded) when the gateway declines.
    """
    customer = store.customer(invoice.customer_id)
    if not customer.gateway_ref:
        raise StateError(f"customer {customer.id} has no card on file")
    if invoice.status != "open" or invoice.amount_due <= 0:
        raise StateError(f"invoice {invoice.id} has nothing to collect")
    charge = gateway.charge(
        customer.gateway_ref,
        money.round_money(invoice.amount_due),
        invoice.currency,
        idempotency_key=f"{invoice.id}-{invoice.attempts}",
    )
    return record_payment(store, invoice, invoice.amount_due, on, "card", charge.id)


def paid_total(store: Store, invoice_id: str) -> float:
    return money.sum_money(p.amount - p.refunded for p in store.payments_of(invoice_id))
