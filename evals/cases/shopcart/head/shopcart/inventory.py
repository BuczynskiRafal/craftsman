"""Stock levels and reservations.

At checkout the cart's items are *reserved*, then the order is saved and the reservation is
*committed* (taken off the stock). If saving fails the reservation is *released*. Reservations
are per cart; reserving again for the same cart replaces the earlier reservation.

All state changes happen under ``self._lock``: the web layer calls checkout from several threads.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from shopcart.errors import NotFound, OutOfStock, ValidationError
from shopcart.validation import require_sku


class Inventory:
    def __init__(self, levels: dict[str, int] | None = None) -> None:
        self._on_hand: dict[str, int] = {}
        self._reserved: dict[str, dict[str, int]] = {}
        self._lock = threading.Lock()
        for sku, level in (levels or {}).items():
            self.set_level(sku, level)

    def set_level(self, sku: str, level: int) -> None:
        if level < 0:
            raise ValidationError(f"{sku}: negative stock")
        with self._lock:
            self._on_hand[require_sku(sku)] = level

    def on_hand(self, sku: str) -> int:
        return self._on_hand.get(require_sku(sku), 0)

    def reserved(self, sku: str) -> int:
        sku = require_sku(sku)
        return sum(items.get(sku, 0) for items in self._reserved.values())

    def available(self, sku: str) -> int:
        with self._lock:
            return self._available(require_sku(sku), ignore_cart=None)

    def _available(self, sku: str, ignore_cart: str | None) -> int:
        held = sum(q.get(sku, 0) for cart, q in self._reserved.items() if cart != ignore_cart)
        return self._on_hand.get(sku, 0) - held

    def reserve(self, cart_id: str, items: dict[str, int]) -> None:
        """Reserve all of ``items`` for the cart or nothing (raises OutOfStock)."""
        wanted = {require_sku(sku): qty for sku, qty in items.items() if qty > 0}
        with self._lock:
            for sku, qty in sorted(wanted.items()):
                free = self._available(sku, ignore_cart=cart_id)
                if qty > free:
                    raise OutOfStock(sku, qty, max(free, 0))
            self._reserved[cart_id] = wanted

    def release(self, cart_id: str) -> None:
        with self._lock:
            self._reserved.pop(cart_id, None)

    def commit(self, cart_id: str) -> dict[str, int]:
        """Take the cart's reservation off the stock; returns what was taken."""
        with self._lock:
            try:
                items = self._reserved.pop(cart_id)
            except KeyError:
                raise NotFound(f"no reservation for {cart_id}") from None
            for sku, qty in items.items():
                self._on_hand[sku] = self._on_hand.get(sku, 0) - qty
            return dict(items)

    def restock(self, items: dict[str, int]) -> None:
        """Put items back on the shelf (a cancelled order)."""
        with self._lock:
            for sku, qty in items.items():
                sku = require_sku(sku)
                self._on_hand[sku] = self._on_hand.get(sku, 0) + qty

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._on_hand)

    @classmethod
    def load(cls, path: Path) -> Inventory:
        path = Path(path)
        if not path.exists():
            return cls()
        return cls({sku: int(level) for sku, level in json.loads(path.read_text(encoding="utf-8")).items()})

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.snapshot(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
