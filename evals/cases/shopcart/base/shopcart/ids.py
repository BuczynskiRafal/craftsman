"""Identifiers.

Ids are ``<prefix>-<number>`` with the number zero padded to six digits, e.g. ``cart-000012``.
They are allocated by the store (see ``Store.next_id``) so that two processes sharing a data
directory never hand out the same id.
"""

from __future__ import annotations

import re

PREFIXES = {"cart": "cart", "order": "ord"}
_ID = re.compile(r"^(?P<prefix>[a-z]+)-(?P<number>\d{6,})$")


def format_id(kind: str, number: int) -> str:
    try:
        prefix = PREFIXES[kind]
    except KeyError:
        raise ValueError(f"unknown id kind: {kind}") from None
    return f"{prefix}-{number:06d}"


def parse_id(text: str) -> tuple[str, int]:
    match = _ID.match(text)
    if not match:
        raise ValueError(f"not an id: {text!r}")
    return match.group("prefix"), int(match.group("number"))


def is_id(text: str, kind: str) -> bool:
    match = _ID.match(text or "")
    return bool(match) and match.group("prefix") == PREFIXES.get(kind)
