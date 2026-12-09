"""Human-readable reports for the CLI (``syncer summary`` / ``syncer log``)."""

from __future__ import annotations

from typing import Iterable

from .errors import SyncError, TransportError
from .metrics import SyncSummary
from .oplog import OpRecord


def human_bytes(n: int) -> str:
    value = float(n)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{n} B"  # pragma: no cover


def render_summary(summary: SyncSummary) -> str:
    lines = [
        f"operations: {summary.operations} ({summary.succeeded} ok, {summary.failed} failed)",
        f"retried:    {summary.retried_operations} operation(s), {summary.extra_attempts} extra attempt(s)",
        f"uploaded:   {human_bytes(summary.bytes_up)}",
        f"downloaded: {human_bytes(summary.bytes_down)}",
        f"time:       {summary.duration_ms} ms",
    ]
    if summary.by_op:
        lines.append("by type:    " + ", ".join(f"{k}={v}" for k, v in summary.by_op.items()))
    if summary.errors:
        lines.append("errors:     " + ", ".join(f"{k}={v}" for k, v in summary.errors.items()))
    return "\n".join(lines)


def render_log(records: Iterable[OpRecord]) -> str:
    rows = []
    for r in records:
        tries = f" x{r.attempts}" if r.attempts > 1 else ""
        status = r.status if r.status == "ok" else f"error:{r.error_code}"
        rows.append(f"{r.sync_id} #{r.seq:<3} {r.op:<8} {r.path} {status}{tries} {r.duration_ms}ms")
    return "\n".join(rows)


def describe_error(exc: BaseException) -> str:
    """One line for the user; says whether trying again later can help."""
    if isinstance(exc, TransportError):
        hint = "temporary, try again later" if exc.retryable else "permanent"
        return f"{exc.code}: {exc} ({hint})"
    if isinstance(exc, SyncError):
        return f"{exc.code}: {exc}"
    return f"internal error: {exc!r}"
