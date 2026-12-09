"""Stock movements: the append-only ledger behind every quantity change.

Every code path that changes ``Item.quantity`` appends exactly one movement
per item it changes, with ``delta = new_quantity - old_quantity``, in the same
transaction. The low-stock report (last movement date), the weekly report
(received/issued totals) and ``reports.reconcile`` read only the movements.

Add new reasons to :data:`REASONS` rather than reusing an unrelated one.
"""

from __future__ import annotations

from datetime import datetime

from .errors import ValidationError
from .models import Item, Movement
from .storage import Snapshot

RECEIVE = "receive"
ISSUE = "issue"
TRANSFER = "transfer"
COUNT = "count"
SALE = "sale"
INITIAL = "initial"

REASONS = frozenset({RECEIVE, ISSUE, TRANSFER, COUNT, SALE, INITIAL})


def record(
    snapshot: Snapshot,
    item: Item,
    delta: int,
    reason: str,
    at: datetime,
    *,
    ref: str = "",
    actor: str = "system",
    location: str | None = None,
) -> Movement | None:
    """Append a movement for ``item`` to ``snapshot``; no-op for ``delta == 0``.

    The caller updates ``item.quantity`` itself (same transaction).
    """
    if reason not in REASONS:
        raise ValidationError(f"unknown movement reason: {reason}")
    if delta == 0:
        return None
    movement = Movement(
        sku=item.sku,
        delta=int(delta),
        reason=reason,
        at=at,
        location=location or item.location,
        ref=ref,
        actor=actor,
    )
    snapshot.add_movement(movement)
    return movement


def history(snapshot: Snapshot, sku: str) -> list[Movement]:
    return sorted(snapshot.movements_for(sku), key=lambda m: m.at)


def last_movement_at(snapshot: Snapshot, sku: str) -> datetime | None:
    moves = snapshot.movements_for(sku)
    return max((m.at for m in moves), default=None)
