"""Storage locations (warehouses, shelves, vans).

Every item references an existing location code; reports look the code up in
``snapshot.locations`` to print the location name.
"""

from __future__ import annotations

import re

from . import audit
from .errors import DuplicateError, NotFoundError, ValidationError
from .models import Location
from .storage import Snapshot, Store

_CODE = re.compile(r"^[A-Z][A-Z0-9-]{0,15}$")


def normalize_code(raw: str) -> str:
    code = (raw or "").strip().upper()
    if not _CODE.match(code):
        raise ValidationError(f"invalid location code: {raw!r}")
    return code


def require(snapshot: Snapshot, code: str) -> Location:
    try:
        return snapshot.locations[normalize_code(code)]
    except KeyError:
        raise NotFoundError(f"unknown location: {code}") from None


def add_location(store: Store, code: str, name: str, *, actor: str = "system") -> Location:
    code = normalize_code(code)
    name = (name or "").strip()
    if not name:
        raise ValidationError("location name is required")
    with store.transaction() as snap:
        if code in snap.locations:
            raise DuplicateError(f"location exists: {code}")
        loc = Location(code, name)
        snap.locations[code] = loc
        audit.record(snap, store.clock.now(), actor, "location.add", code=code)
    return loc


def list_locations(store: Store) -> list[Location]:
    snap = store.read()
    return [snap.locations[c] for c in sorted(snap.locations)]
