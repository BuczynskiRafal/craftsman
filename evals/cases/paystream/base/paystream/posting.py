"""The journal entries each operation posts. Nothing else builds ledger legs.

Every function builds a balanced entry, posts it (``Ledger.post`` raises on any problem) and
returns it. Callers save the store only after the entry is posted.
"""

from __future__ import annotations

import datetime as dt

from paystream import ledger as gl
from paystream import tax
from paystream.ids import IdGenerator
from paystream.models import Customer, Invoice, InvoiceLine, Payment, Refund

REVENUE_ACCOUNTS = {
    "plan": "revenue:subscriptions",
    "proration": "revenue:subscriptions",
    "addon": "revenue:addons",
    "setup": "revenue:setup",
    "adjustment": "revenue:adjustments",
}


def revenue_account(line: InvoiceLine) -> str:
    return REVENUE_ACCOUNTS.get(line.kind, "revenue:other")


def _debit(account: str, amount: float) -> gl.Leg:
    """A leg that debits ``amount``; a negative amount becomes a credit."""
    if amount < 0:
        return gl.Leg(account, credit=-amount)
    return gl.Leg(account, debit=amount)


def _credit(account: str, amount: float) -> gl.Leg:
    """A leg that credits ``amount``; a negative amount becomes a debit."""
    if amount < 0:
        return gl.Leg(account, debit=-amount)
    return gl.Leg(account, credit=amount)


def _post(
    ledger: gl.Ledger, ids: IdGenerator, on: dt.date, memo: str, legs: list[gl.Leg], ref: str
) -> gl.Entry | None:
    """Post the non-zero legs; an operation that moves no money posts nothing."""
    legs = [leg for leg in legs if leg.debit or leg.credit]
    if not legs:
        return None
    return ledger.post(gl.Entry(ids.next("entry"), on, memo, legs, ref))


def invoice_legs(invoice: Invoice) -> list[gl.Leg]:
    """Receivable for the total, revenue per line, the discount and the tax."""
    legs = [_debit(gl.RECEIVABLE, invoice.total)]
    if invoice.discount:
        legs.append(_debit(gl.DISCOUNTS, invoice.discount))
    for line in invoice.lines:
        legs.append(_credit(revenue_account(line), line.amount))
    if invoice.tax:
        legs.append(_credit(tax.tax_account(invoice.tax_region), invoice.tax))
    return legs


def post_invoice(ledger: gl.Ledger, ids: IdGenerator, invoice: Invoice, on: dt.date) -> gl.Entry | None:
    memo = f"invoice {invoice.number or invoice.id}"
    return _post(ledger, ids, on, memo, invoice_legs(invoice), invoice.id)


def post_void(ledger: gl.Ledger, ids: IdGenerator, invoice: Invoice, on: dt.date) -> gl.Entry | None:
    """Reverse the invoice entry: every leg swaps sides."""
    legs = [gl.Leg(leg.account, debit=leg.credit, credit=leg.debit) for leg in invoice_legs(invoice)]
    return _post(ledger, ids, on, f"void {invoice.number or invoice.id}", legs, invoice.id)


def post_payment(ledger: gl.Ledger, ids: IdGenerator, payment: Payment, overpaid: float = 0.0) -> gl.Entry | None:
    """Cash (or customer credit) in, receivable down; an overpayment becomes customer credit."""
    source = gl.CUSTOMER_CREDIT if payment.method == "balance" else gl.CASH
    legs = [
        _debit(source, payment.amount + overpaid),
        _credit(gl.RECEIVABLE, payment.amount),
    ]
    if overpaid:
        legs.append(_credit(gl.CUSTOMER_CREDIT, overpaid))
    return _post(ledger, ids, payment.received_on, f"payment {payment.id}", legs, payment.invoice_id)


def post_refund(ledger: gl.Ledger, ids: IdGenerator, refund: Refund, payment: Payment) -> gl.Entry | None:
    legs = [_debit(gl.REFUNDS, refund.amount), _credit(gl.CASH, refund.amount)]
    return _post(ledger, ids, refund.created_on, f"refund {refund.id} of {payment.id}", legs, payment.invoice_id)


def post_write_off(ledger: gl.Ledger, ids: IdGenerator, invoice: Invoice, on: dt.date) -> gl.Entry | None:
    legs = [_debit(gl.BAD_DEBT, invoice.amount_due), _credit(gl.RECEIVABLE, invoice.amount_due)]
    return _post(ledger, ids, on, f"write off {invoice.number}", legs, invoice.id)


def post_account_credit(
    ledger: gl.Ledger, ids: IdGenerator, customer: Customer, amount: float, on: dt.date, memo: str
) -> gl.Entry | None:
    """Give ``customer`` ``amount`` of account credit taken back from subscription revenue."""
    legs = [_debit("revenue:subscriptions", amount), _credit(gl.CUSTOMER_CREDIT, amount)]
    return _post(ledger, ids, on, memo, legs, customer.id)
