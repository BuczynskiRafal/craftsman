"""The journal entries each operation posts. Nothing else builds ledger legs.

Every function builds a balanced entry, posts it (``Ledger.post`` raises on any problem) and
returns it. Callers save the store only after the entry is posted. Amounts are cents.

Invoices are booked line by line: each line credits its revenue account and, when it is taxable,
the tax on its share of the invoice (after discount) is credited to the region's tax account.
Credit notes reverse exactly that, for the lines they credit.
"""

from __future__ import annotations

import datetime as dt

from paystream import ledger as gl
from paystream import tax
from paystream.ids import IdGenerator
from paystream.models import CreditNote, Customer, Invoice, InvoiceLine, Payment, Refund

REVENUE_ACCOUNTS = {
    "plan": "revenue:subscriptions",
    "proration": "revenue:subscriptions",
    "addon": "revenue:addons",
    "setup": "revenue:setup",
    "adjustment": "revenue:adjustments",
}


def revenue_account(line: InvoiceLine) -> str:
    return REVENUE_ACCOUNTS.get(line.kind, "revenue:other")


def line_tax(invoice: Invoice, net: int) -> int:
    """The tax booked for one invoice line whose amount after discount is ``net``."""
    return tax.tax_on(net, invoice.tax_rate)


def _post(
    ledger: gl.Ledger, ids: IdGenerator, on: dt.date, memo: str, legs: list[gl.Leg], ref: str
) -> gl.Entry | None:
    """Post the non-zero legs; an operation that moves no money posts nothing."""
    legs = [leg for leg in legs if leg.amount]
    if not legs:
        return None
    return ledger.post(gl.Entry(ids.next("entry"), on, memo, legs, ref))


def invoice_legs(invoice: Invoice) -> list[gl.Leg]:
    """Receivable for the total, the discount, and revenue and tax per line."""
    tax_account = tax.tax_account(invoice.tax_region)
    legs = [gl.debit(gl.RECEIVABLE, invoice.total)]
    if invoice.discount:
        legs.append(gl.debit(gl.DISCOUNTS, invoice.discount))
    for line, net in zip(invoice.lines, invoice.line_nets()):
        legs.append(gl.credit(revenue_account(line), line.amount))
        if line.taxable:
            legs.append(gl.credit(tax_account, line_tax(invoice, net)))
    return legs


def post_invoice(ledger: gl.Ledger, ids: IdGenerator, invoice: Invoice, on: dt.date) -> gl.Entry | None:
    memo = f"invoice {invoice.number or invoice.id}"
    return _post(ledger, ids, on, memo, invoice_legs(invoice), invoice.id)


def post_void(ledger: gl.Ledger, ids: IdGenerator, invoice: Invoice, on: dt.date) -> gl.Entry | None:
    """Reverse the invoice entry: every leg changes sign."""
    legs = [gl.Leg(leg.account, -leg.amount) for leg in invoice_legs(invoice)]
    return _post(ledger, ids, on, f"void {invoice.number or invoice.id}", legs, invoice.id)


def post_payment(ledger: gl.Ledger, ids: IdGenerator, payment: Payment, overpaid: int = 0) -> gl.Entry | None:
    """Cash (or customer credit) in, receivable down; an overpayment becomes customer credit."""
    source = gl.CUSTOMER_CREDIT if payment.method == "balance" else gl.CASH
    legs = [
        gl.debit(source, payment.amount + overpaid),
        gl.credit(gl.RECEIVABLE, payment.amount),
    ]
    if overpaid:
        legs.append(gl.credit(gl.CUSTOMER_CREDIT, overpaid))
    return _post(ledger, ids, payment.received_on, f"payment {payment.id}", legs, payment.invoice_id)


def post_refund(ledger: gl.Ledger, ids: IdGenerator, refund: Refund, payment: Payment) -> gl.Entry | None:
    legs = [gl.debit(gl.REFUNDS, refund.amount), gl.credit(gl.CASH, refund.amount)]
    return _post(ledger, ids, refund.created_on, f"refund {refund.id} of {payment.id}", legs, payment.invoice_id)


def post_write_off(ledger: gl.Ledger, ids: IdGenerator, invoice: Invoice, on: dt.date) -> gl.Entry | None:
    legs = [gl.debit(gl.BAD_DEBT, invoice.amount_due), gl.credit(gl.RECEIVABLE, invoice.amount_due)]
    return _post(ledger, ids, on, f"write off {invoice.number}", legs, invoice.id)


def post_account_credit(
    ledger: gl.Ledger, ids: IdGenerator, customer: Customer, cents: int, on: dt.date, memo: str
) -> gl.Entry | None:
    """Give ``customer`` ``cents`` of account credit taken back from subscription revenue."""
    legs = [gl.debit("revenue:subscriptions", cents), gl.credit(gl.CUSTOMER_CREDIT, cents)]
    return _post(ledger, ids, on, memo, legs, customer.id)


def credit_note_legs(note: CreditNote, invoice: Invoice) -> list[gl.Leg]:
    """Revenue and tax back per credited line; the receivable (or customer credit) goes down."""
    tax_account = tax.tax_account(invoice.tax_region)
    legs = []
    for line in note.lines:
        legs.append(gl.debit(line.revenue_account, line.amount))
        legs.append(gl.debit(tax_account, line.tax))
    legs.append(gl.credit(gl.RECEIVABLE, note.applied))
    legs.append(gl.credit(gl.CUSTOMER_CREDIT, note.to_balance))
    return legs


def post_credit_note(ledger: gl.Ledger, ids: IdGenerator, note: CreditNote, invoice: Invoice) -> gl.Entry | None:
    return _post(ledger, ids, note.issued_on, f"credit note {note.number}", credit_note_legs(note, invoice), invoice.id)
