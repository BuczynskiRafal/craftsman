"""Records kept in the store.

Every record has ``to_dict``/``from_dict`` with an explicit field list; ``Store.snapshot``
uses them, so a field that is not listed there does not survive ``save``/``load``.

Invoice lifecycle (``InvoiceStatus``)::

    draft --issue--> open --payments cover total--> paid
    draft/open (nothing paid) --void--> void

``reports.py``, ``statements.py`` and ``dunning.py`` *whitelist* the statuses they know
(an invoice with any other status is silently left out of the revenue report, the customer
statement and dunning). A new status therefore means updating all three.

Issued invoices are immutable documents: once ``issued_at`` is set, nothing changes an
invoice's lines (quantities, prices, discounts, tax). The revenue report and the customer
statement read the very same ``InvoiceLine`` objects, so code that needs adjusted figures
works on its own copies (``dataclasses.replace``) and never writes to ``invoice.lines``.
The only fields that move after issue are ``status``, ``amount_paid_cents`` and the void
fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .clock import from_iso, to_iso


class InvoiceStatus:
    DRAFT = "draft"
    OPEN = "open"
    PAID = "paid"
    VOID = "void"
    ALL = (DRAFT, OPEN, PAID, VOID)


@dataclass
class Customer:
    customer_id: str
    name: str
    email: str
    currency: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "customer_id": self.customer_id,
            "name": self.name,
            "email": self.email,
            "currency": self.currency,
            "created_at": to_iso(self.created_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Customer":
        return cls(data["customer_id"], data["name"], data["email"], data["currency"], from_iso(data["created_at"]))


@dataclass
class InvoiceLine:
    line_no: int
    product: str
    description: str
    quantity: int
    unit_price_cents: int
    tax_code: str
    discount_cents: int = 0
    tax_cents: int = 0

    @property
    def gross_cents(self) -> int:
        return self.quantity * self.unit_price_cents

    @property
    def net_cents(self) -> int:
        return self.gross_cents - self.discount_cents

    @property
    def total_cents(self) -> int:
        return self.net_cents + self.tax_cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "line_no": self.line_no,
            "product": self.product,
            "description": self.description,
            "quantity": self.quantity,
            "unit_price_cents": self.unit_price_cents,
            "tax_code": self.tax_code,
            "discount_cents": self.discount_cents,
            "tax_cents": self.tax_cents,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InvoiceLine":
        return cls(
            data["line_no"],
            data["product"],
            data["description"],
            data["quantity"],
            data["unit_price_cents"],
            data["tax_code"],
            data["discount_cents"],
            data["tax_cents"],
        )


@dataclass
class Invoice:
    invoice_id: str
    customer_id: str
    currency: str
    status: str
    lines: list[InvoiceLine]
    created_at: datetime
    due_days: int = 30
    issued_at: datetime | None = None
    due_at: datetime | None = None
    amount_paid_cents: int = 0
    voided_at: datetime | None = None
    void_reason: str = ""

    @property
    def net_total_cents(self) -> int:
        return sum(line.net_cents for line in self.lines)

    @property
    def tax_total_cents(self) -> int:
        return sum(line.tax_cents for line in self.lines)

    @property
    def total_cents(self) -> int:
        return self.net_total_cents + self.tax_total_cents

    @property
    def balance_due_cents(self) -> int:
        if self.status not in (InvoiceStatus.OPEN, InvoiceStatus.PAID):
            return 0
        return self.total_cents - self.amount_paid_cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "invoice_id": self.invoice_id,
            "customer_id": self.customer_id,
            "currency": self.currency,
            "status": self.status,
            "lines": [line.to_dict() for line in self.lines],
            "created_at": to_iso(self.created_at),
            "due_days": self.due_days,
            "issued_at": to_iso(self.issued_at),
            "due_at": to_iso(self.due_at),
            "amount_paid_cents": self.amount_paid_cents,
            "voided_at": to_iso(self.voided_at),
            "void_reason": self.void_reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Invoice":
        return cls(
            invoice_id=data["invoice_id"],
            customer_id=data["customer_id"],
            currency=data["currency"],
            status=data["status"],
            lines=[InvoiceLine.from_dict(item) for item in data["lines"]],
            created_at=from_iso(data["created_at"]),
            due_days=data["due_days"],
            issued_at=from_iso(data["issued_at"]),
            due_at=from_iso(data["due_at"]),
            amount_paid_cents=data["amount_paid_cents"],
            voided_at=from_iso(data["voided_at"]),
            void_reason=data["void_reason"],
        )


@dataclass
class Payment:
    payment_id: str
    invoice_id: str
    customer_id: str
    amount_cents: int
    currency: str
    method: str
    idempotency_key: str
    received_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "payment_id": self.payment_id,
            "invoice_id": self.invoice_id,
            "customer_id": self.customer_id,
            "amount_cents": self.amount_cents,
            "currency": self.currency,
            "method": self.method,
            "idempotency_key": self.idempotency_key,
            "received_at": to_iso(self.received_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Payment":
        return cls(
            data["payment_id"],
            data["invoice_id"],
            data["customer_id"],
            data["amount_cents"],
            data["currency"],
            data["method"],
            data["idempotency_key"],
            from_iso(data["received_at"]),
        )


@dataclass(frozen=True)
class Posting:
    account: str
    debit_cents: int = 0
    credit_cents: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"account": self.account, "debit_cents": self.debit_cents, "credit_cents": self.credit_cents}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Posting":
        return cls(data["account"], data["debit_cents"], data["credit_cents"])


@dataclass(frozen=True)
class LedgerEntry:
    entry_id: str
    at: datetime
    kind: str
    currency: str
    postings: tuple[Posting, ...]
    invoice_id: str = ""
    customer_id: str = ""
    memo: str = ""

    @property
    def debit_total(self) -> int:
        return sum(p.debit_cents for p in self.postings)

    @property
    def credit_total(self) -> int:
        return sum(p.credit_cents for p in self.postings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "at": to_iso(self.at),
            "kind": self.kind,
            "currency": self.currency,
            "postings": [p.to_dict() for p in self.postings],
            "invoice_id": self.invoice_id,
            "customer_id": self.customer_id,
            "memo": self.memo,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LedgerEntry":
        return cls(
            data["entry_id"],
            from_iso(data["at"]),
            data["kind"],
            data["currency"],
            tuple(Posting.from_dict(p) for p in data["postings"]),
            data["invoice_id"],
            data["customer_id"],
            data["memo"],
        )


@dataclass(frozen=True)
class IdempotencyRecord:
    scope: str
    key: str
    fingerprint: str
    result_id: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "key": self.key,
            "fingerprint": self.fingerprint,
            "result_id": self.result_id,
            "created_at": to_iso(self.created_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IdempotencyRecord":
        return cls(data["scope"], data["key"], data["fingerprint"], data["result_id"], from_iso(data["created_at"]))


@dataclass(frozen=True)
class AuditEntry:
    at: datetime
    action: str
    subject: str
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"at": to_iso(self.at), "action": self.action, "subject": self.subject, "detail": dict(self.detail)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AuditEntry":
        return cls(from_iso(data["at"]), data["action"], data["subject"], dict(data["detail"]))
