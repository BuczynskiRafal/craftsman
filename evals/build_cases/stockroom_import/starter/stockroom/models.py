"""Domain records and their JSON representation.

The records are plain dataclasses; they do not validate business rules (that
is the job of ``inventory.py`` and friends) but they do round-trip through the
store document via ``to_dict`` / ``from_dict``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .clock import format_ts, parse_ts


@dataclass
class Location:
    code: str
    name: str

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "name": self.name}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Location":
        return cls(code=data["code"], name=data["name"])


@dataclass
class Item:
    """An item kept in stock.

    ``quantity`` is the on-hand count. It is a cached total: it must always be
    equal to the sum of ``delta`` over the item's movements (``reports.reconcile``
    checks this). Change it only together with a :class:`Movement`.

    ``reorder_level`` is the threshold of the low-stock report; ``0`` switches
    the alert off for the item.
    """

    sku: str
    name: str
    location: str
    quantity: int
    reorder_level: int
    unit_cost_cents: int
    updated_at: datetime
    archived: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "name": self.name,
            "location": self.location,
            "quantity": self.quantity,
            "reorder_level": self.reorder_level,
            "unit_cost_cents": self.unit_cost_cents,
            "updated_at": format_ts(self.updated_at),
            "archived": self.archived,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Item":
        return cls(
            sku=data["sku"],
            name=data["name"],
            location=data["location"],
            quantity=int(data["quantity"]),
            reorder_level=int(data["reorder_level"]),
            unit_cost_cents=int(data["unit_cost_cents"]),
            updated_at=parse_ts(data["updated_at"]),
            archived=bool(data.get("archived", False)),
        )


@dataclass
class Movement:
    """One change of an item's on-hand quantity (append-only ledger).

    ``delta`` is signed: positive for stock coming in, negative for stock going
    out. ``reason`` is one of ``movements.REASONS``. ``ref`` is a free-form
    reference (purchase order, sales order id, ...). ``location`` is where the
    stock came in or went out; moving an item books a pair of ``transfer``
    movements (out at the old location, in at the new one).
    """

    sku: str
    delta: int
    reason: str
    at: datetime
    location: str
    ref: str = ""
    actor: str = "system"

    def to_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "delta": self.delta,
            "reason": self.reason,
            "at": format_ts(self.at),
            "location": self.location,
            "ref": self.ref,
            "actor": self.actor,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Movement":
        return cls(
            sku=data["sku"],
            delta=int(data["delta"]),
            reason=data["reason"],
            at=parse_ts(data["at"]),
            location=data["location"],
            ref=data.get("ref", ""),
            actor=data.get("actor", "system"),
        )


@dataclass
class AuditEntry:
    at: datetime
    actor: str
    action: str
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"at": format_ts(self.at), "actor": self.actor, "action": self.action, "detail": self.detail}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AuditEntry":
        return cls(at=parse_ts(data["at"]), actor=data["actor"], action=data["action"], detail=dict(data.get("detail", {})))
