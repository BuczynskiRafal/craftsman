"""SKU normalization.

A SKU is the primary key of an item. Users type SKUs in many shapes
(``ab-12``, ``AB 12``, `` ab_12 ``); they all denote the same item ``AB-12``.

Invariant: every key in ``store.items`` is the output of :func:`normalize_sku`,
and every lookup (``search.find``, ``inventory.*``, ``sync``) normalizes the
user's input with the same function before using it. Anything that stores an
item under a non-normalized key makes it invisible to lookups.
"""

from __future__ import annotations

import re

from .errors import ValidationError

_SEPARATORS = re.compile(r"[\s_./]+")
_DASHES = re.compile(r"-{2,}")
_VALID = re.compile(r"^[A-Z0-9]+(-[A-Z0-9]+)*$")
MAX_LENGTH = 32


def normalize_sku(raw: str) -> str:
    """Return the canonical form of ``raw``.

    >>> normalize_sku(" ab_12 ")
    'AB-12'
    >>> normalize_sku("x.9/z")
    'X-9-Z'
    """
    if not isinstance(raw, str):
        raise ValidationError(f"SKU must be text, got {type(raw).__name__}")
    text = _SEPARATORS.sub("-", raw.strip().upper())
    text = _DASHES.sub("-", text).strip("-")
    if not text:
        raise ValidationError("SKU is empty")
    if len(text) > MAX_LENGTH:
        raise ValidationError(f"SKU longer than {MAX_LENGTH} characters: {text}")
    if not _VALID.match(text):
        raise ValidationError(f"SKU contains invalid characters: {raw!r}")
    return text


def is_normalized(sku: str) -> bool:
    try:
        return normalize_sku(sku) == sku
    except ValidationError:
        return False
