"""Nightly sync with the webshop and the supplier price list.

``apply_sales`` books webshop orders as ``sale`` movements; ``apply_prices``
updates unit costs from the supplier's list (``read_price_list`` reads the
spreadsheet the supplier mails us). Both are bulk operations and
follow the bulk rules from docs/ARCHITECTURE.md:

* the whole batch is one ``store.transaction()`` (one lock, one commit): a
  failure half-way leaves the store exactly as it was;
* a bad record is skipped and reported, it does not abort the batch;
* records are matched by ``normalize_sku`` (the feeds use lower case SKUs);
* re-running the same feed is a no-op (sales are keyed by order id).
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any, Iterable

from . import audit, movements
from .errors import StockroomError, ValidationError
from .money import parse_money
from .sku import normalize_sku
from .storage import Store


@dataclass
class SyncResult:
    applied: int = 0
    duplicates: int = 0
    rejected: list[tuple[int, str]] = field(default_factory=list)


def _seen_refs(snap) -> set[str]:
    return {m.ref for m in snap.movements if m.reason == movements.SALE and m.ref}


def apply_sales(store: Store, orders: Iterable[dict[str, Any]], *, actor: str = "sync") -> SyncResult:
    """Book sales. Each order: ``{"order_id": str, "sku": str, "quantity": int}``."""
    result = SyncResult()
    with store.transaction() as snap:
        now = store.clock.now()
        seen = _seen_refs(snap)
        for index, order in enumerate(orders):
            try:
                ref = f"order:{str(order['order_id']).strip()}"
                sku = normalize_sku(str(order["sku"]))
                quantity = int(order["quantity"])
                if quantity <= 0:
                    raise ValidationError("quantity must be positive")
            except (KeyError, TypeError, ValueError, StockroomError) as exc:
                result.rejected.append((index, f"bad record: {exc}"))
                continue
            if ref in seen:
                result.duplicates += 1
                continue
            item = snap.get_item(sku)
            if item is None or item.archived:
                result.rejected.append((index, f"unknown SKU: {sku}"))
                continue
            taken = min(quantity, item.quantity)
            if taken < quantity:
                result.rejected.append((index, f"{sku}: only {item.quantity} on hand, booked {taken}"))
            item.quantity -= taken
            item.updated_at = now
            movements.record(snap, item, -taken, movements.SALE, now, ref=ref, actor=actor)
            seen.add(ref)
            result.applied += 1
        audit.record(snap, now, actor, "sync.sales", applied=result.applied, rejected=len(result.rejected))
    return result


def apply_prices(store: Store, prices: Iterable[dict[str, Any]], *, actor: str = "sync") -> SyncResult:
    """Update unit costs. Each record: ``{"sku": str, "unit_cost": "12.345"}``."""
    result = SyncResult()
    with store.transaction() as snap:
        now = store.clock.now()
        for index, record in enumerate(prices):
            try:
                sku = normalize_sku(str(record["sku"]))
                cost = parse_money(str(record["unit_cost"]))
            except (KeyError, StockroomError) as exc:
                result.rejected.append((index, f"bad record: {exc}"))
                continue
            item = snap.get_item(sku)
            if item is None or item.archived:
                result.rejected.append((index, f"unknown SKU: {sku}"))
                continue
            if item.unit_cost_cents == cost:
                result.duplicates += 1
                continue
            item.unit_cost_cents = cost
            item.updated_at = now
            result.applied += 1
        audit.record(snap, now, actor, "sync.prices", applied=result.applied, rejected=len(result.rejected))
    return result


def read_sheet(path: str) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """Read a CSV file saved from a spreadsheet program.

    These files come from Excel or LibreOffice on whatever machine the sender
    has, so:

    * the text is UTF-8, often starting with a byte order mark; older Excel
      versions ("CSV (Windows)") save Windows-1252 instead;
    * the separator is ``,`` or, with European regional settings, ``;`` (the
      amounts then have a decimal comma, which ``parse_money`` accepts);
    * header cells come in any case, with stray spaces.

    Returns the header (stripped, lower case) and the data rows as
    ``(line, cells)`` where ``line`` is the row's line number in the file (the
    header is line 1). Rows whose cells are all blank are left out. Raises
    :class:`ValidationError` for an empty or unreadable file.
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1252")
        except UnicodeDecodeError:
            raise ValidationError(f"{path}: not a text file") from None
    first = text.split("\n", 1)[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        header = next(reader, None)
        if header is None:
            raise ValidationError(f"{path}: empty file")
        rows: list[tuple[int, list[str]]] = []
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if any(cell.strip() for cell in cells):
                rows.append((line, cells))
    except csv.Error as exc:
        raise ValidationError(f"{path}: malformed CSV: {exc}") from None
    return [cell.strip().lower() for cell in header], rows


def read_price_list(path: str) -> list[dict[str, Any]]:
    """Records for :func:`apply_prices` from the supplier's ``sku,unit_cost`` sheet."""
    header, rows = read_sheet(path)
    missing = [column for column in ("sku", "unit_cost") if column not in header]
    if missing:
        raise ValidationError(f"{path}: missing column(s): {', '.join(missing)}")
    records = []
    for _line, cells in rows:
        record = dict(zip(header, (cell.strip() for cell in cells)))
        records.append({"sku": record.get("sku", ""), "unit_cost": record.get("unit_cost", "")})
    return records
