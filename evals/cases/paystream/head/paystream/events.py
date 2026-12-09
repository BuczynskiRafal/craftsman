"""Audit trail: one event per state change, kept in the store and never rewritten."""

from __future__ import annotations

import datetime as dt
from typing import Any

from paystream.store import Store

KINDS = (
    "customer.created",
    "subscription.created",
    "subscription.changed",
    "subscription.cancelled",
    "subscription.renewed",
    "invoice.finalized",
    "invoice.voided",
    "payment.received",
    "payment.refunded",
    "credit_note.issued",
    "dunning.retry",
    "dunning.written_off",
)


def record(store: Store, on: dt.date, kind: str, **data: Any) -> dict[str, Any]:
    """Append an event; ``data`` must be JSON-serializable."""
    if kind not in KINDS:
        raise ValueError(f"unknown event kind {kind!r}")
    event = {"on": on.isoformat(), "kind": kind, **data}
    store.events.append(event)
    return event


def history(store: Store, ref: str) -> list[dict[str, Any]]:
    """Events that mention ``ref`` in any of their values, oldest first."""
    return [e for e in store.events if ref in (str(v) for v in e.values())]
