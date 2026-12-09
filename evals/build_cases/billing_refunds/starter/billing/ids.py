"""Sequential, prefix-tagged ids (``inv_000001``).

Counters live in ``store.counters`` so ids stay unique across save/load.
"""

from __future__ import annotations


def next_id(store, prefix: str) -> str:
    value = store.counters.get(prefix, 0) + 1
    store.counters[prefix] = value
    return f"{prefix}_{value:06d}"
