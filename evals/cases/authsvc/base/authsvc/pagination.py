"""Limit/offset paging used by every list function."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, List, TypeVar

from .errors import ValidationError

T = TypeVar("T")

DEFAULT_LIMIT = 50
MAX_LIMIT = 500


def clamp(limit: int | None, offset: int | None) -> tuple[int, int]:
    """A valid ``(limit, offset)``: limit within 1..MAX_LIMIT, offset not negative."""
    limit = DEFAULT_LIMIT if limit is None else int(limit)
    offset = 0 if offset is None else int(offset)
    if limit < 1:
        raise ValidationError("limit must be at least 1")
    if offset < 0:
        raise ValidationError("offset must not be negative")
    return min(limit, MAX_LIMIT), offset


@dataclass
class Page(Generic[T]):
    items: List[T]
    total: int
    limit: int
    offset: int

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.items) < self.total
