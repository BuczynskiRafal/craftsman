"""Audit trail.

Every mutating operation appends one :class:`AuditEntry` describing *who* did
*what*, inside the same transaction as the change itself. ``stockroom audit``
prints the trail.
"""

from __future__ import annotations

from typing import Any

from .models import AuditEntry
from .storage import Snapshot


def record(snapshot: Snapshot, at, actor: str, action: str, **detail: Any) -> AuditEntry:
    entry = AuditEntry(at=at, actor=actor or "system", action=action, detail=dict(detail))
    snapshot.audit.append(entry)
    return entry


def recent(snapshot: Snapshot, limit: int = 20) -> list[AuditEntry]:
    return list(snapshot.audit[-limit:])
