"""``BillingService``: the public API, composed of one mixin per feature."""

from __future__ import annotations

import json
import os

from .audit import AuditLog
from .clock import Clock, SystemClock
from .customers import CustomersMixin
from .fsutil import atomic_write_text
from .idempotency import IdempotencyLog
from .invoices import InvoicesMixin
from .ledger import Ledger
from .payments import PaymentsMixin
from .store import Store


class BillingService(CustomersMixin, InvoicesMixin, PaymentsMixin):
    def __init__(self, *, clock: Clock | None = None, store: Store | None = None) -> None:
        self.clock = clock or SystemClock()
        self.store = store or Store()
        self.ledger = Ledger(self.store)
        self.audit = AuditLog(self.store)
        self.idempotency = IdempotencyLog(self.store)

    def save(self, path: str | os.PathLike[str]) -> None:
        with self.store.lock:
            text = json.dumps(self.store.snapshot(), indent=1, sort_keys=True)
        atomic_write_text(path, text + "\n")

    @classmethod
    def load(cls, path: str | os.PathLike[str], *, clock: Clock | None = None) -> "BillingService":
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return cls(clock=clock, store=Store.restore(data))
