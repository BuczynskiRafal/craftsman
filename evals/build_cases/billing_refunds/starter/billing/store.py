"""In-memory state of one billing deployment.

Rules for code that touches the store:

* State-changing service methods run under ``store.lock`` for their whole
  read-check-write sequence; :func:`billing.txn.mutating` takes it for you.
* Look records up with the getters (``get_customer``, ``get_invoice``...): unknown ids raise
  ``NotFound``, never ``KeyError``.
* Every collection that must survive a restart is listed in ``COLLECTIONS``;
  :meth:`snapshot` / :meth:`restore` iterate over it. A dict or list hung on the store (or on
  the service) that is not listed there is lost on ``BillingService.load``.
"""

from __future__ import annotations

import threading
from typing import Any

from .errors import NotFound, ValidationError
from .models import AuditEntry, Customer, IdempotencyRecord, Invoice, LedgerEntry, Payment

SNAPSHOT_VERSION = 1


class Store:
    # (attribute, record class, key function); key None means the collection is a list.
    COLLECTIONS = (
        ("customers", Customer, lambda r: r.customer_id),
        ("invoices", Invoice, lambda r: r.invoice_id),
        ("payments", Payment, lambda r: r.payment_id),
        ("ledger", LedgerEntry, None),
        ("idempotency", IdempotencyRecord, lambda r: (r.scope, r.key)),
        ("audit", AuditEntry, None),
    )

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.counters: dict[str, int] = {}
        self.customers: dict[str, Customer] = {}
        self.invoices: dict[str, Invoice] = {}
        self.payments: dict[str, Payment] = {}
        self.ledger: list[LedgerEntry] = []
        self.idempotency: dict[tuple[str, str], IdempotencyRecord] = {}
        self.audit: list[AuditEntry] = []

    # -- getters ---------------------------------------------------------
    def get_customer(self, customer_id: object) -> Customer:
        customer = self.customers.get(customer_id) if isinstance(customer_id, str) else None
        if customer is None:
            raise NotFound("customer", str(customer_id))
        return customer

    def get_invoice(self, invoice_id: object) -> Invoice:
        invoice = self.invoices.get(invoice_id) if isinstance(invoice_id, str) else None
        if invoice is None:
            raise NotFound("invoice", str(invoice_id))
        return invoice

    def get_payment(self, payment_id: object) -> Payment:
        payment = self.payments.get(payment_id) if isinstance(payment_id, str) else None
        if payment is None:
            raise NotFound("payment", str(payment_id))
        return payment

    def invoices_for(self, customer_id: str) -> list[Invoice]:
        return [inv for inv in self.invoices.values() if inv.customer_id == customer_id]

    def payments_for(self, invoice_id: str) -> list[Payment]:
        return [p for p in self.payments.values() if p.invoice_id == invoice_id]

    # -- persistence -------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            data: dict[str, Any] = {"version": SNAPSHOT_VERSION, "counters": dict(self.counters)}
            for name, _cls, key in self.COLLECTIONS:
                records = getattr(self, name)
                values = records if key is None else records.values()
                data[name] = [record.to_dict() for record in values]
            return data

    @classmethod
    def restore(cls, data: dict[str, Any]) -> "Store":
        if data.get("version") != SNAPSHOT_VERSION:
            raise ValidationError(f"unsupported snapshot version {data.get('version')!r}")
        store = cls()
        store.counters = {str(k): int(v) for k, v in data.get("counters", {}).items()}
        for name, record_cls, key in cls.COLLECTIONS:
            records = [record_cls.from_dict(item) for item in data.get(name, [])]
            if key is None:
                setattr(store, name, records)
            else:
                setattr(store, name, {key(record): record for record in records})
        return store
