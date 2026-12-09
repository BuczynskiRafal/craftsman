"""Audit trail.

One entry per successful state-changing call, written by :func:`billing.txn.mutating` with
the method name as ``action`` and the id of the record acted on as ``subject``. Failed calls
leave no entry. Finance exports the trail monthly (``AuditLog.for_subject`` is what support
uses to answer "who changed this invoice").
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import AuditEntry


class AuditLog:
    def __init__(self, store) -> None:
        self.store = store

    def record(self, *, action: str, subject: str, at: datetime, detail: dict[str, Any] | None = None) -> AuditEntry:
        entry = AuditEntry(at=at, action=action, subject=subject, detail=dict(detail or {}))
        self.store.audit.append(entry)
        return entry

    def entries(self) -> list[AuditEntry]:
        return list(self.store.audit)

    def for_subject(self, subject: str) -> list[AuditEntry]:
        return [entry for entry in self.store.audit if entry.subject == subject]
