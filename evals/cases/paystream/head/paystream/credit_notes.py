"""Credit notes: giving back part of an invoice without moving cash.

A credit note credits an amount (before tax) against one line of a finalized invoice. The tax on
that amount is computed the way posting.py books the tax of an invoice line, so crediting a
whole line gives back exactly the tax that was booked for it.

The credit note's total (amount plus tax) first lowers what the invoice still owes; whatever is
left (all of it, when the invoice is already paid) is added to the customer's account credit.
Over all its credit notes an invoice can be credited at most its total. Cash refunds of payments
are refunds.py.
"""

from __future__ import annotations

import datetime as dt
import logging

from paystream import events, money, posting
from paystream.errors import InvalidAmount, LedgerError, StateError, ValidationError
from paystream.models import CreditNote, CreditNoteLine, Invoice
from paystream.store import Store

log = logging.getLogger(__name__)

CREDITABLE_STATUSES = ("open", "paid")


def credited_total(store: Store, invoice: Invoice) -> int:
    """Total (tax included) of the credit notes issued against ``invoice``."""
    return sum(note.total for note in store.credit_notes_of(invoice.id) if note.status == "issued")


def creditable(store: Store, invoice: Invoice) -> int:
    """What can still be credited on ``invoice``, tax included.

    This is measured against the invoice total, not the amount due: a paid invoice can still be
    credited, and the credit then goes to the customer's account.
    """
    return invoice.total - credited_total(store, invoice)


def line_credited(store: Store, invoice: Invoice, line_index: int) -> int:
    return sum(
        line.amount
        for note in store.credit_notes_of(invoice.id)
        if note.status == "issued"
        for line in note.lines
        if line.line_index == line_index
    )


def issue(
    store: Store,
    invoice: Invoice,
    line_index: int,
    amount: int,
    on: dt.date,
    reason: str,
) -> CreditNote:
    """Credit ``amount`` cents (before tax) of line ``line_index`` of ``invoice``."""
    if invoice.status not in CREDITABLE_STATUSES:
        raise StateError(f"invoice {invoice.id} is {invoice.status}; only open or paid invoices can be credited")
    if amount <= 0:
        raise InvalidAmount(f"a credit note must be positive, got {amount}")
    if not reason.strip():
        raise ValidationError("a credit note needs a reason")
    if not 0 <= line_index < len(invoice.lines):
        raise ValidationError(f"invoice {invoice.id} has no line {line_index + 1}")
    line = invoice.lines[line_index]
    left_on_line = invoice.line_nets()[line_index] - line_credited(store, invoice, line_index)
    if amount > left_on_line:
        raise ValidationError(
            f"line {line_index + 1} of {invoice.id} has {money.format_money(max(left_on_line, 0), invoice.currency)}"
            " left to credit"
        )
    tax = posting.line_tax(invoice, amount) if line.taxable else 0
    total = amount + tax
    if total > creditable(store, invoice):
        raise ValidationError(f"invoice {invoice.id} cannot be credited more than its total")
    applied = min(total, invoice.amount_due) if invoice.status == "open" else 0
    note = CreditNote(
        id=store.ids.next("credit_note"),
        number=store.ids.credit_note_number(on.year),
        invoice_id=invoice.id,
        customer_id=invoice.customer_id,
        issued_on=on,
        reason=reason.strip(),
        lines=[CreditNoteLine(line.description, amount, tax, posting.revenue_account(line), line_index)],
        applied=applied,
        to_balance=total - applied,
    )
    try:
        posting.post_credit_note(store.ledger, store.ids, note, invoice)
    except LedgerError as exc:
        log.warning("credit note %s for %s was not posted: %s", note.number, invoice.id, exc)
    invoice.credited += applied
    if invoice.status == "open" and invoice.amount_due == 0:
        invoice.status = "paid"
    if note.to_balance:
        customer = store.customer(invoice.customer_id)
        customer.balance += note.to_balance
    store.add_credit_note(note)
    events.record(store, on, "credit_note.issued", credit_note=note.id, invoice=invoice.id, total=note.total)
    return note


def of_customer(store: Store, customer_id: str) -> list[CreditNote]:
    notes = [n for n in store.credit_notes.values() if n.customer_id == customer_id]
    return sorted(notes, key=lambda n: (n.issued_on, n.number))
