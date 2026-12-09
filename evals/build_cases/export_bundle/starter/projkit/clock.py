"""Time source.

Nothing in projkit calls ``datetime.now()`` or ``time.time()`` directly: time
comes from an injected clock (``Workspace(clock=...)``), so tests can freeze it
and so artifacts stay reproducible. All datetimes are timezone-aware UTC and are
serialized with :func:`isoformat` (``2031-05-04T08:30:00Z``).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Protocol

from .errors import ValidationError


class Clock(Protocol):
    def now(self) -> datetime:  # pragma: no cover - protocol
        ...


class SystemClock:
    """The real wall clock (UTC)."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FrozenClock:
    """A clock that only moves when told to. Used by tests and by reproducible builds."""

    def __init__(self, at: datetime) -> None:
        self._at = require_aware(at)

    def now(self) -> datetime:
        return self._at

    def advance(self, **delta: float) -> datetime:
        self._at = self._at + timedelta(**delta)
        return self._at

    def set(self, at: datetime) -> None:
        self._at = require_aware(at)


def require_aware(value: datetime) -> datetime:
    """Return ``value`` converted to UTC; naive datetimes are rejected."""
    if not isinstance(value, datetime):
        raise ValidationError(f"expected a datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValidationError("naive datetimes are not allowed; pass a timezone-aware value")
    return value.astimezone(timezone.utc)


def isoformat(value: datetime) -> str:
    """Canonical text form used in every document projkit writes."""
    value = require_aware(value).replace(microsecond=0)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str) -> datetime:
    """Inverse of :func:`isoformat` (also accepts ``+00:00`` offsets)."""
    if not isinstance(text, str):
        raise ValidationError("timestamp must be a string")
    raw = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError(f"bad timestamp: {text!r}") from exc
    return require_aware(parsed)
