"""Sequential, human-readable identifiers (cus_0001, inv_0042, ...)."""

from __future__ import annotations

PREFIXES = {
    "customer": "cus",
    "subscription": "sub",
    "invoice": "inv",
    "payment": "pay",
    "refund": "ref",
    "credit_note": "cn",
    "entry": "je",
}


class IdGenerator:
    """Hands out ids per kind from counters that are saved with the store."""

    def __init__(self, counters: dict[str, int] | None = None) -> None:
        self.counters: dict[str, int] = dict(counters or {})

    def next(self, kind: str) -> str:
        prefix = PREFIXES.get(kind, kind[:3])
        value = self.counters.get(kind, 0) + 1
        self.counters[kind] = value
        return f"{prefix}_{value:04d}"

    def invoice_number(self, year: int) -> str:
        """Invoice numbers restart every year: 2024-000017."""
        key = f"invoice_number:{year}"
        value = self.counters.get(key, 0) + 1
        self.counters[key] = value
        return f"{year}-{value:06d}"

    def credit_note_number(self, year: int) -> str:
        """Credit notes have their own yearly sequence: CN-2024-000003."""
        key = f"credit_note_number:{year}"
        value = self.counters.get(key, 0) + 1
        self.counters[key] = value
        return f"CN-{year}-{value:06d}"
