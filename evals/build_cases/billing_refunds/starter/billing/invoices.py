"""Invoices: drafting, discounts, issuing and voiding.

See ``models.py`` for the lifecycle. Money rules from ``money.py`` apply: line tax is
``percent_of(net, rate)`` per line, discounts are spread over lines with ``allocate``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import timedelta
from typing import Any

from .errors import ValidationError
from .ids import next_id
from .ledger import reversal
from .models import Invoice, InvoiceLine, InvoiceStatus, Posting
from .money import allocate, require_cents, require_positive_cents
from .normalize import normalize_product, normalize_quantity, normalize_text
from .tax import parse_tax_code, tax_account, tax_for
from .txn import mutating


def _parse_lines(lines: Iterable[Mapping[str, Any]]) -> list[InvoiceLine]:
    parsed = []
    for number, raw in enumerate(lines, start=1):
        if not isinstance(raw, Mapping):
            raise ValidationError("each line must be a mapping")
        unknown = set(raw) - {"product", "description", "quantity", "unit_price_cents", "tax_code"}
        if unknown:
            raise ValidationError(f"unknown line fields: {sorted(unknown)}")
        product = normalize_product(raw.get("product"))
        parsed.append(
            InvoiceLine(
                line_no=number,
                product=product,
                description=normalize_text(raw.get("description", product), "description", max_len=200),
                quantity=normalize_quantity(raw.get("quantity", 1)),
                unit_price_cents=require_cents(raw.get("unit_price_cents"), "unit_price_cents"),
                tax_code=parse_tax_code(raw.get("tax_code", "standard")),
            )
        )
        if parsed[-1].unit_price_cents < 0:
            raise ValidationError("unit_price_cents must not be negative")
    if not parsed:
        raise ValidationError("an invoice needs at least one line")
    return parsed


def issue_postings(invoice: Invoice) -> list[Posting]:
    """Ledger postings that recognise an issued invoice (see ledger.py)."""
    postings = [Posting("receivable", debit_cents=invoice.total_cents)]
    for line in invoice.lines:
        postings.append(Posting(f"revenue:{line.product}", credit_cents=line.net_cents))
        postings.append(Posting(tax_account(line.tax_code), credit_cents=line.tax_cents))
    return postings


class InvoicesMixin:
    @mutating(subject="result.invoice_id")
    def create_invoice(self, customer_id: str, lines: Iterable[Mapping[str, Any]], *, due_days: int = 30) -> Invoice:
        customer = self.store.get_customer(customer_id)
        if isinstance(due_days, bool) or not isinstance(due_days, int) or not 0 <= due_days <= 365:
            raise ValidationError("due_days must be 0..365")
        invoice = Invoice(
            invoice_id=next_id(self.store, "inv"),
            customer_id=customer.customer_id,
            currency=customer.currency,
            status=InvoiceStatus.DRAFT,
            lines=_parse_lines(lines),
            created_at=self.clock.now(),
            due_days=due_days,
        )
        self.store.invoices[invoice.invoice_id] = invoice
        return invoice

    @mutating(subject="invoice_id")
    def apply_discount(self, invoice_id: str, discount_cents: int) -> Invoice:
        """Spread a discount over the lines of a draft, in proportion to their net amounts."""
        invoice = self.store.get_invoice(invoice_id)
        discount = require_positive_cents(discount_cents, "discount_cents")
        if invoice.status != InvoiceStatus.DRAFT:
            raise ValidationError("discounts can only be applied to drafts")
        if discount > invoice.net_total_cents:
            raise ValidationError("discount exceeds the invoice net total")
        parts = allocate(discount, [line.net_cents for line in invoice.lines])
        for line, part in zip(invoice.lines, parts):
            line.discount_cents += part
        return invoice

    @mutating(subject="invoice_id")
    def issue_invoice(self, invoice_id: str) -> Invoice:
        invoice = self.store.get_invoice(invoice_id)
        if invoice.status != InvoiceStatus.DRAFT:
            raise ValidationError(f"only drafts can be issued (invoice is {invoice.status})")
        if invoice.net_total_cents <= 0:
            raise ValidationError("cannot issue an invoice with a zero total")
        now = self.clock.now()
        for line in invoice.lines:
            line.tax_cents = tax_for(line.net_cents, line.tax_code)
        invoice.issued_at = now
        invoice.due_at = now + timedelta(days=invoice.due_days)
        invoice.status = InvoiceStatus.OPEN
        self.ledger.post(
            "issue",
            at=now,
            currency=invoice.currency,
            postings=issue_postings(invoice),
            invoice_id=invoice.invoice_id,
            customer_id=invoice.customer_id,
        )
        return invoice

    @mutating(subject="invoice_id")
    def void_invoice(self, invoice_id: str, reason: str) -> Invoice:
        """Cancel an invoice nothing was paid on. Issued invoices are reversed in the ledger."""
        invoice = self.store.get_invoice(invoice_id)
        reason = normalize_text(reason, "reason")
        if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.OPEN):
            raise ValidationError(f"cannot void a {invoice.status} invoice")
        if invoice.amount_paid_cents:
            raise ValidationError("cannot void an invoice with payments")
        now = self.clock.now()
        if invoice.status == InvoiceStatus.OPEN:
            for entry in self.ledger.entries(invoice_id=invoice.invoice_id):
                if entry.kind == "issue":
                    self.ledger.post(
                        "void",
                        at=now,
                        currency=invoice.currency,
                        postings=reversal(entry.postings),
                        invoice_id=invoice.invoice_id,
                        customer_id=invoice.customer_id,
                        memo=reason,
                    )
        invoice.status = InvoiceStatus.VOID
        invoice.voided_at = now
        invoice.void_reason = reason
        return invoice

    def get_invoice(self, invoice_id: str) -> Invoice:
        return self.store.get_invoice(invoice_id)

    def list_invoices(self, customer_id: str | None = None, *, status: str | None = None) -> list[Invoice]:
        invoices = self.store.invoices.values()
        out = [
            inv
            for inv in invoices
            if (customer_id is None or inv.customer_id == customer_id) and (status is None or inv.status == status)
        ]
        return sorted(out, key=lambda inv: inv.invoice_id)
