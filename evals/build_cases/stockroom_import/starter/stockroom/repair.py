"""``stockroom repair``: fix ledger drift found by ``reports.reconcile``.

For each item whose cached quantity differs from its movements, append a
``count`` movement that brings the ledger in line with the on-hand quantity
(the physical count is trusted). Runs under the store lock and commits once.
"""

from __future__ import annotations

from . import audit, movements, reports
from .storage import Store


def repair(store: Store, *, actor: str = "repair") -> list[str]:
    fixed: list[str] = []
    with store.lock():
        drift = reports.reconcile(store)
        if not drift:
            return fixed
        snap = store.read()
        now = store.clock.now()
        for d in drift:
            item = snap.get_item(d.sku)
            if item is None:
                continue
            movements.record(snap, item, d.quantity - d.ledger, movements.COUNT, now, ref="repair", actor=actor)
            fixed.append(d.sku)
        audit.record(snap, now, actor, "repair", skus=fixed)
        store._commit(snap)
    return fixed
