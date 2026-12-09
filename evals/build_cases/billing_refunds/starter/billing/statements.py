"""Customer statements (what the customer portal shows under "Your invoices").

Lists the customer's issued invoices whose status is in ``STATEMENT_STATUSES`` with what is
still owed on each: ``total - amount_paid``. Drafts and voided invoices are not shown.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .models import InvoiceStatus

STATEMENT_STATUSES = (InvoiceStatus.OPEN, InvoiceStatus.PAID)


@dataclass(frozen=True)
class StatementRow:
    invoice_id: str
    status: str
    issued_at: datetime
    due_at: datetime
    total_cents: int
    paid_cents: int

    @property
    def balance_due_cents(self) -> int:
        return self.total_cents - self.paid_cents


@dataclass
class Statement:
    customer_id: str
    currency: str
    rows: list[StatementRow] = field(default_factory=list)

    @property
    def balance_due_cents(self) -> int:
        return sum(row.balance_due_cents for row in self.rows)

    def row(self, invoice_id: str) -> StatementRow | None:
        return next((r for r in self.rows if r.invoice_id == invoice_id), None)


def customer_statement(svc, customer_id: str) -> Statement:
    with svc.store.lock:
        customer = svc.store.get_customer(customer_id)
        statement = Statement(customer.customer_id, customer.currency)
        for invoice in svc.store.invoices_for(customer.customer_id):
            if invoice.status not in STATEMENT_STATUSES:
                continue
            statement.rows.append(
                StatementRow(
                    invoice_id=invoice.invoice_id,
                    status=invoice.status,
                    issued_at=invoice.issued_at,
                    due_at=invoice.due_at,
                    total_cents=invoice.total_cents,
                    paid_cents=invoice.amount_paid_cents,
                )
            )
    statement.rows.sort(key=lambda r: (r.issued_at, r.invoice_id))
    return statement
