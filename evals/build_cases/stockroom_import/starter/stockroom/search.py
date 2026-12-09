"""Item lookup and search.

``find`` is an exact lookup by SKU; ``search`` matches SKU prefixes and name
words. Both normalize the user's SKU text with :func:`sku.normalize_sku` and
look it up directly as a key of ``snapshot.items`` (see sku.py for the
invariant on keys).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import ValidationError
from .models import Item
from .sku import normalize_sku
from .storage import Snapshot, Store

_WORD = re.compile(r"[a-z0-9]+")


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


@dataclass(frozen=True)
class Hit:
    item: Item
    score: int


def find(store: Store, sku: str, *, snapshot: Snapshot | None = None) -> Item | None:
    """Exact lookup; archived items are not returned."""
    snap = snapshot or store.read()
    try:
        key = normalize_sku(sku)
    except ValidationError:
        return None
    item = snap.items.get(key)
    if item is None or item.archived:
        return None
    return item


def search(store: Store, text: str, *, limit: int = 20, location: str | None = None) -> list[Hit]:
    """Rank active items: exact SKU 100, SKU prefix 50, +10 per matching name word."""
    snap = store.read()
    query_words = _words(text)
    try:
        query_sku = normalize_sku(text)
    except ValidationError:
        query_sku = ""
    hits: list[Hit] = []
    for sku, item in snap.items.items():
        if item.archived:
            continue
        if location and item.location != location.strip().upper():
            continue
        score = 0
        if query_sku and sku == query_sku:
            score += 100
        elif query_sku and sku.startswith(query_sku):
            score += 50
        score += 10 * len(query_words & _words(item.name))
        if score:
            hits.append(Hit(item, score))
    hits.sort(key=lambda h: (-h.score, h.item.sku))
    return hits[:limit]
