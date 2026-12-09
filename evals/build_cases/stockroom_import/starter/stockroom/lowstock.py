"""Low-stock report.

An active item is low when ``quantity <= reorder_level``; ``reorder_level == 0``
means the item is not tracked and never appears. Rows carry the location name
and the date of the last movement (from the movement ledger).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from . import movements
from .storage import Store


@dataclass(frozen=True)
class LowStockRow:
    sku: str
    name: str
    location: str
    location_name: str
    quantity: int
    reorder_level: int
    shortfall: int
    last_movement_at: datetime | None


def low_stock(store: Store, *, location: str | None = None) -> list[LowStockRow]:
    snap = store.read()
    rows: list[LowStockRow] = []
    for item in snap.active_items():
        if item.reorder_level == 0 or item.quantity > item.reorder_level:
            continue
        if location and item.location != location.upper():
            continue
        loc = snap.locations[item.location]
        rows.append(
            LowStockRow(
                sku=item.sku,
                name=item.name,
                location=item.location,
                location_name=loc.name,
                quantity=item.quantity,
                reorder_level=item.reorder_level,
                shortfall=item.reorder_level - item.quantity,
                last_movement_at=movements.last_movement_at(snap, item.sku),
            )
        )
    rows.sort(key=lambda r: (-r.shortfall, r.sku))
    return rows


def format_rows(rows: list[LowStockRow]) -> list[str]:
    lines = []
    for r in rows:
        last = r.last_movement_at.date().isoformat() if r.last_movement_at else "never"
        lines.append(f"{r.sku:<12} {r.quantity:>5}/{r.reorder_level:<5} {r.location_name:<20} last move {last}")
    return lines
