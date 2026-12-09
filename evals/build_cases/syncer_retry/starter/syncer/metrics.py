"""Sync metrics computed from oplog records.

``summarize`` treats every record as one logical operation (see the invariants in ``oplog.py``):
``operations`` is the number of records, ``failed`` the number of operations that ended in an
error, and retries are derived from ``attempts``. Dashboards alert on ``failed`` and on
``failure_rate``; a request that failed and then succeeded on a later attempt is a retry, not a
failure.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

from .oplog import OpRecord


@dataclass(frozen=True)
class SyncSummary:
    operations: int = 0
    succeeded: int = 0
    failed: int = 0
    retried_operations: int = 0
    extra_attempts: int = 0
    bytes_up: int = 0
    bytes_down: int = 0
    duration_ms: int = 0
    by_op: dict[str, int] = field(default_factory=dict)
    errors: dict[str, int] = field(default_factory=dict)

    @property
    def failure_rate(self) -> float:
        return self.failed / self.operations if self.operations else 0.0


def summarize(records: Iterable[OpRecord]) -> SyncSummary:
    ops = succeeded = failed = retried = extra = up = down = duration = 0
    by_op: Counter[str] = Counter()
    errors: Counter[str] = Counter()
    for rec in records:
        ops += 1
        by_op[rec.op] += 1
        duration += rec.duration_ms
        if rec.attempts > 1:
            retried += 1
            extra += rec.attempts - 1
        if rec.status == "ok":
            succeeded += 1
            up += rec.bytes_up
            down += rec.bytes_down
        else:
            failed += 1
            errors[rec.error_code or "unknown"] += 1
    return SyncSummary(
        operations=ops,
        succeeded=succeeded,
        failed=failed,
        retried_operations=retried,
        extra_attempts=extra,
        bytes_up=up,
        bytes_down=down,
        duration_ms=duration,
        by_op=dict(sorted(by_op.items())),
        errors=dict(sorted(errors.items())),
    )


def summarize_by_sync(records: Iterable[OpRecord]) -> dict[str, SyncSummary]:
    grouped: dict[str, list[OpRecord]] = {}
    for rec in records:
        grouped.setdefault(rec.sync_id, []).append(rec)
    return {sync_id: summarize(recs) for sync_id, recs in grouped.items()}
