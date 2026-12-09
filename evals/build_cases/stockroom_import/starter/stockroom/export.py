"""CSV export of the item list (``stockroom export FILE.csv``).

Columns, in order: ``sku,name,quantity,location,reorder_level,unit_cost``.
``unit_cost`` is written with :func:`money.format_money` (``"12.50"``).
"""

from __future__ import annotations

import csv
import io

from .money import format_money
from .storage import Store, atomic_write

COLUMNS = ("sku", "name", "quantity", "location", "reorder_level", "unit_cost")


def export_rows(store: Store, *, include_archived: bool = False) -> list[dict[str, str]]:
    snap = store.read()
    rows = []
    for sku, item in sorted(snap.items.items()):
        if item.archived and not include_archived:
            continue
        rows.append(
            {
                "sku": sku,
                "name": item.name,
                "quantity": str(item.quantity),
                "location": item.location,
                "reorder_level": str(item.reorder_level),
                "unit_cost": format_money(item.unit_cost_cents),
            }
        )
    return rows


def export_csv(store: Store, path: str, *, include_archived: bool = False) -> int:
    rows = export_rows(store, include_archived=include_archived)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write(path, buf.getvalue())
    return len(rows)
