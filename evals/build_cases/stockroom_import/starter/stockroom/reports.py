"""Valuation and ledger consistency reports."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .money import extend
from .storage import Store


@dataclass(frozen=True)
class Valuation:
    total_cents: int
    by_location: dict[str, int]
    item_count: int


def inventory_value(store: Store) -> Valuation:
    snap = store.read()
    by_location: dict[str, int] = defaultdict(int)
    count = 0
    for item in snap.active_items():
        by_location[item.location] += extend(item.unit_cost_cents, item.quantity)
        count += 1
    return Valuation(sum(by_location.values()), dict(by_location), count)


@dataclass(frozen=True)
class Discrepancy:
    sku: str
    quantity: int
    ledger: int


def reconcile(store: Store) -> list[Discrepancy]:
    """Items whose cached quantity differs from the sum of their movements."""
    snap = store.read()
    ledger: dict[str, int] = defaultdict(int)
    for m in snap.movements:
        ledger[m.sku] += m.delta
    out = []
    for sku, item in sorted(snap.items.items()):
        if item.quantity != ledger.get(sku, 0):
            out.append(Discrepancy(sku, item.quantity, ledger.get(sku, 0)))
    for sku in sorted(set(ledger) - set(snap.items)):
        out.append(Discrepancy(sku, 0, ledger[sku]))
    return out
