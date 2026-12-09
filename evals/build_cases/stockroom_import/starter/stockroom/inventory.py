"""Item mutators: the public write API of the library.

Every function here follows the same shape::

    sku = normalize_sku(sku)                  # keys are normalized
    with store.transaction() as snap:         # lock + one atomic commit
        now = store.clock.now()               # aware UTC, injectable
        ...change the item, set item.updated_at = now...
        movements.record(snap, item, delta, reason, now, ...)   # if quantity changed
        audit.record(snap, now, actor, "<action>", ...)

New write paths (bulk tools included) must keep that shape so the reports,
search and sync keep working on the data they produce.
"""

from __future__ import annotations

from . import audit, config, movements
from .errors import DuplicateError, InsufficientStock, NotFoundError, ValidationError
from .locations import require as require_location
from .models import Item
from .money import parse_money
from .sku import normalize_sku
from .storage import Snapshot, Store


def _positive(quantity: int, what: str = "quantity") -> int:
    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise ValidationError(f"{what} must be an integer")
    if quantity <= 0:
        raise ValidationError(f"{what} must be positive")
    return quantity


def _non_negative(value: int, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{what} must be an integer")
    if value < 0:
        raise ValidationError(f"{what} must not be negative")
    return value


def _get(snap: Snapshot, sku: str) -> Item:
    item = snap.get_item(sku)
    if item is None or item.archived:
        raise NotFoundError(f"unknown SKU: {sku}")
    return item


def register_item(
    store: Store,
    sku: str,
    name: str,
    *,
    location: str = config.DEFAULT_LOCATION,
    quantity: int = 0,
    reorder_level: int = config.DEFAULT_REORDER_LEVEL,
    unit_cost: str | int = 0,
    actor: str = "system",
) -> Item:
    """Create an item. ``unit_cost`` is text (``"12.50"``) or integer cents."""
    sku = normalize_sku(sku)
    name = (name or "").strip()
    if not name:
        raise ValidationError("item name is required")
    _non_negative(quantity, "quantity")
    _non_negative(reorder_level, "reorder level")
    cost = unit_cost if isinstance(unit_cost, int) else parse_money(unit_cost)
    with store.transaction() as snap:
        existing = snap.get_item(sku)
        if existing is not None and not existing.archived:
            raise DuplicateError(f"SKU already exists: {sku}")
        loc = require_location(snap, location)
        now = store.clock.now()
        item = Item(
            sku=sku,
            name=name,
            location=loc.code,
            quantity=quantity,
            reorder_level=reorder_level,
            unit_cost_cents=cost,
            updated_at=now,
        )
        # An archived SKU always has 0 on hand (see archive()), so the opening
        # movement is the full quantity in both cases.
        snap.put_item(item)
        movements.record(snap, item, quantity, movements.INITIAL, now, actor=actor)
        audit.record(snap, now, actor, "item.register", sku=sku)
    return item


def receive(store: Store, sku: str, quantity: int, *, ref: str = "", actor: str = "system") -> Item:
    sku = normalize_sku(sku)
    _positive(quantity)
    with store.transaction() as snap:
        item = _get(snap, sku)
        now = store.clock.now()
        item.quantity += quantity
        item.updated_at = now
        movements.record(snap, item, quantity, movements.RECEIVE, now, ref=ref, actor=actor)
        audit.record(snap, now, actor, "stock.receive", sku=sku, quantity=quantity, ref=ref)
    return item


def issue(store: Store, sku: str, quantity: int, *, ref: str = "", actor: str = "system") -> Item:
    sku = normalize_sku(sku)
    _positive(quantity)
    with store.transaction() as snap:
        item = _get(snap, sku)
        if item.quantity < quantity:
            raise InsufficientStock(f"{sku}: on hand {item.quantity}, requested {quantity}")
        now = store.clock.now()
        item.quantity -= quantity
        item.updated_at = now
        movements.record(snap, item, -quantity, movements.ISSUE, now, ref=ref, actor=actor)
        audit.record(snap, now, actor, "stock.issue", sku=sku, quantity=quantity, ref=ref)
    return item


def count(store: Store, sku: str, counted: int, *, actor: str = "system") -> Item:
    """Stocktake: set the on-hand quantity to what was physically counted."""
    sku = normalize_sku(sku)
    _non_negative(counted, "counted quantity")
    with store.transaction() as snap:
        item = _get(snap, sku)
        now = store.clock.now()
        delta = counted - item.quantity
        item.quantity = counted
        item.updated_at = now
        movements.record(snap, item, delta, movements.COUNT, now, actor=actor)
        audit.record(snap, now, actor, "stock.count", sku=sku, counted=counted, delta=delta)
    return item


def transfer(store: Store, sku: str, to_location: str, *, actor: str = "system") -> Item:
    """Move the whole stock of an item to another location."""
    sku = normalize_sku(sku)
    with store.transaction() as snap:
        item = _get(snap, sku)
        dest = require_location(snap, to_location)
        if dest.code == item.location:
            return item
        now = store.clock.now()
        source = item.location
        if item.quantity:
            movements.record(snap, item, -item.quantity, movements.TRANSFER, now, actor=actor, location=source)
            movements.record(snap, item, item.quantity, movements.TRANSFER, now, actor=actor, location=dest.code)
        item.location = dest.code
        item.updated_at = now
        audit.record(snap, now, actor, "stock.transfer", sku=sku, source=source, dest=dest.code)
    return item


def update_details(
    store: Store,
    sku: str,
    *,
    name: str | None = None,
    reorder_level: int | None = None,
    unit_cost: str | int | None = None,
    actor: str = "system",
) -> Item:
    """Change descriptive fields. ``None`` means "leave unchanged"; 0 is a value."""
    sku = normalize_sku(sku)
    if name is not None and not name.strip():
        raise ValidationError("item name cannot be blank")
    if reorder_level is not None:
        _non_negative(reorder_level, "reorder level")
    cost = None
    if unit_cost is not None:
        cost = unit_cost if isinstance(unit_cost, int) else parse_money(unit_cost)
    with store.transaction() as snap:
        item = _get(snap, sku)
        changed = {}
        if name is not None and name.strip() != item.name:
            item.name = name.strip()
            changed["name"] = item.name
        if reorder_level is not None and reorder_level != item.reorder_level:
            item.reorder_level = reorder_level
            changed["reorder_level"] = reorder_level
        if cost is not None and cost != item.unit_cost_cents:
            item.unit_cost_cents = cost
            changed["unit_cost_cents"] = cost
        if changed:
            now = store.clock.now()
            item.updated_at = now
            audit.record(snap, now, actor, "item.update", sku=sku, **changed)
    return item


def archive(store: Store, sku: str, *, actor: str = "system") -> Item:
    sku = normalize_sku(sku)
    with store.transaction() as snap:
        item = _get(snap, sku)
        if item.quantity:
            raise ValidationError(f"{sku} still has {item.quantity} on hand; issue or count it to 0 first")
        now = store.clock.now()
        item.archived = True
        item.updated_at = now
        audit.record(snap, now, actor, "item.archive", sku=sku)
    return item
