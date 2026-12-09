"""Persistence: the whole state is one JSON document.

``Store.load`` reads the document (an absent file is an empty store), ``Store.save`` writes it to
a temporary file next to it and renames it over the old one, so a crash never leaves half a file.
When the format changes, bump FORMAT_VERSION and teach ``load`` to read the older format.

Format history:
  1. amounts are floats in dollars, ledger legs have ``debit`` and ``credit``.
  2. amounts are integer cents, ledger legs have one signed ``amount``; credit notes.
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from paystream import money
from paystream.errors import NotFound, StoreError
from paystream.ids import IdGenerator
from paystream.ledger import Ledger
from paystream.models import CreditNote, Customer, Invoice, Payment, Refund, Subscription

FORMAT_VERSION = 2

# Amount fields that format 1 stored as dollars, per collection.
_V1_AMOUNTS = {
    "customers": ("balance",),
    "invoices": ("subtotal", "discount", "tax", "total", "paid"),
    "payments": ("amount", "refunded"),
    "refunds": ("amount",),
}
_V1_LINE_AMOUNTS = ("amount", "unit_price")


def _to_cents(record: dict[str, Any], fields: tuple[str, ...]) -> None:
    for name in fields:
        if name in record:
            record[name] = money.from_dollars(record[name])


def upgrade_v1(data: dict[str, Any]) -> dict[str, Any]:
    """Read a format 1 document as format 2: dollars become cents, legs become signed."""
    data = copy.deepcopy(data)
    for collection, fields in _V1_AMOUNTS.items():
        for record in data.get(collection, []):
            _to_cents(record, fields)
    for invoice in data.get("invoices", []):
        for line in invoice.get("lines", []):
            _to_cents(line, _V1_LINE_AMOUNTS)
    for entry in data.get("ledger", {}).get("entries", []):
        legs = []
        for leg in entry.get("legs", []):
            amount = money.from_dollars(leg.get("debit", 0)) - money.from_dollars(leg.get("credit", 0))
            legs.append({"account": leg["account"], "amount": amount})
        entry["legs"] = legs
    data["version"] = 2
    return data


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.customers: dict[str, Customer] = {}
        self.subscriptions: dict[str, Subscription] = {}
        self.invoices: dict[str, Invoice] = {}
        self.payments: dict[str, Payment] = {}
        self.refunds: dict[str, Refund] = {}
        self.credit_notes: dict[str, CreditNote] = {}
        self.ledger = Ledger()
        self.ids = IdGenerator()
        self.redemptions: dict[str, int] = {}
        self.events: list[dict[str, Any]] = []

    # -- lookups ---------------------------------------------------------------------------

    def customer(self, customer_id: str) -> Customer:
        try:
            return self.customers[customer_id]
        except KeyError:
            raise NotFound(f"no customer {customer_id!r}") from None

    def subscription(self, subscription_id: str) -> Subscription:
        try:
            return self.subscriptions[subscription_id]
        except KeyError:
            raise NotFound(f"no subscription {subscription_id!r}") from None

    def invoice(self, invoice_id: str) -> Invoice:
        try:
            return self.invoices[invoice_id]
        except KeyError:
            pass
        for invoice in self.invoices.values():
            if invoice.number and invoice.number == invoice_id:
                return invoice
        raise NotFound(f"no invoice {invoice_id!r}")

    def payment(self, payment_id: str) -> Payment:
        try:
            return self.payments[payment_id]
        except KeyError:
            raise NotFound(f"no payment {payment_id!r}") from None

    def invoices_of(self, customer_id: str) -> list[Invoice]:
        return [inv for inv in self.invoices.values() if inv.customer_id == customer_id]

    def open_invoices(self, customer_id: str | None = None) -> list[Invoice]:
        """Open invoices, oldest due date first (payments are applied in this order)."""
        found = [
            inv
            for inv in self.invoices.values()
            if inv.status == "open" and (customer_id is None or inv.customer_id == customer_id)
        ]
        return sorted(found, key=lambda inv: (inv.due_on or inv.issued_on, inv.id))

    def payments_of(self, invoice_id: str) -> list[Payment]:
        return [p for p in self.payments.values() if p.invoice_id == invoice_id]

    def credit_note(self, note_id: str) -> CreditNote:
        for note in self.credit_notes.values():
            if note_id in (note.id, note.number):
                return note
        raise NotFound(f"no credit note {note_id!r}")

    def credit_notes_of(self, invoice_id: str) -> list[CreditNote]:
        return [n for n in self.credit_notes.values() if n.invoice_id == invoice_id]

    # -- adding ------------------------------------------------------------------------------

    def add_customer(self, customer: Customer) -> Customer:
        self.customers[customer.id] = customer
        return customer

    def add_subscription(self, subscription: Subscription) -> Subscription:
        self.subscriptions[subscription.id] = subscription
        return subscription

    def add_invoice(self, invoice: Invoice) -> Invoice:
        self.invoices[invoice.id] = invoice
        return invoice

    def add_payment(self, payment: Payment) -> Payment:
        self.payments[payment.id] = payment
        return payment

    def add_refund(self, refund: Refund) -> Refund:
        self.refunds[refund.id] = refund
        return refund

    def add_credit_note(self, note: CreditNote) -> CreditNote:
        self.credit_notes[note.id] = note
        return note

    # -- persistence ----------------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "customers": [c.to_dict() for c in self.customers.values()],
            "subscriptions": [s.to_dict() for s in self.subscriptions.values()],
            "invoices": [i.to_dict() for i in self.invoices.values()],
            "payments": [p.to_dict() for p in self.payments.values()],
            "refunds": [r.to_dict() for r in self.refunds.values()],
            "credit_notes": [n.to_dict() for n in self.credit_notes.values()],
            "ledger": self.ledger.to_dict(),
            "counters": dict(self.ids.counters),
            "redemptions": dict(self.redemptions),
            "events": list(self.events),
        }

    def _fill(self, data: dict[str, Any]) -> None:
        version = data.get("version", 1)
        if version > FORMAT_VERSION:
            raise StoreError(f"data file has format {version}, this version reads up to {FORMAT_VERSION}")
        try:
            if version < 2:
                data = upgrade_v1(data)
            for raw in data.get("customers", []):
                self.add_customer(Customer.from_dict(raw))
            for raw in data.get("subscriptions", []):
                self.add_subscription(Subscription.from_dict(raw))
            for raw in data.get("invoices", []):
                self.add_invoice(Invoice.from_dict(raw))
            for raw in data.get("payments", []):
                self.add_payment(Payment.from_dict(raw))
            for raw in data.get("refunds", []):
                self.add_refund(Refund.from_dict(raw))
            for raw in data.get("credit_notes", []):
                self.add_credit_note(CreditNote.from_dict(raw))
            self.ledger = Ledger.from_dict(data.get("ledger", {}))
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            raise StoreError(f"{self.path}: corrupt record: {exc!r}") from None
        self.ids = IdGenerator(data.get("counters", {}))
        self.redemptions = dict(data.get("redemptions", {}))
        self.events = list(data.get("events", []))

    @classmethod
    def load(cls, path: Path) -> "Store":
        store = cls(path)
        if not path.exists():
            return store
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StoreError(f"{path}: {exc}") from None
        store._fill(data)
        return store

    def save(self) -> None:
        if self.path is None:
            raise StoreError("store has no path")
        text = json.dumps(self.to_dict(), indent=1, sort_keys=True)
        directory = self.path.parent
        directory.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=self.path.name, suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
