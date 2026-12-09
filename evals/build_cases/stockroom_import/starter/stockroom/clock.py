"""Time source for stockroom.

Conventions (see docs/ARCHITECTURE.md, "Time"):

* All timestamps the library stores are timezone-aware and in UTC.
  Reports (``weekly.py``, ``lowstock.py``) compare stored timestamps with
  aware datetimes; a naive datetime in the store makes them raise
  ``TypeError: can't compare offset-naive and offset-aware datetimes``.
* Library code never calls ``datetime.now()`` / ``datetime.utcnow()``
  directly. It asks the store's clock (``store.clock.now()``) so tests can
  pin the time with :class:`FixedClock`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


class Clock:
    """Interface: ``now()`` returns an aware UTC datetime."""

    def now(self) -> datetime:  # pragma: no cover - interface
        raise NotImplementedError


class SystemClock(Clock):
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FixedClock(Clock):
    """A clock for tests. ``advance`` moves it forward."""

    def __init__(self, at: datetime) -> None:
        self._at = ensure_utc(at)

    def now(self) -> datetime:
        return self._at

    def advance(self, **kwargs: float) -> datetime:
        self._at = self._at + timedelta(**kwargs)
        return self._at


def ensure_utc(value: datetime) -> datetime:
    """Return ``value`` converted to UTC; reject naive datetimes."""
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError(f"naive datetime not allowed: {value!r}")
    return value.astimezone(timezone.utc)


def format_ts(value: datetime) -> str:
    """Serialize a timestamp for the store (ISO 8601)."""
    return value.isoformat()


def parse_ts(text: str) -> datetime:
    """Parse a timestamp written by :func:`format_ts`."""
    return datetime.fromisoformat(text)
