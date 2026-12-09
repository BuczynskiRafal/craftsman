"""Time source.

All timestamps in the library are timezone-aware UTC datetimes and come from the injected
clock (``self.clock`` on the service). Never call ``datetime.now()`` directly: reports cut
periods by ``at`` timestamps and tests freeze time with :class:`FrozenClock`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .errors import ValidationError


class Clock:
    def now(self) -> datetime:  # pragma: no cover - interface
        raise NotImplementedError


class SystemClock(Clock):
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FrozenClock(Clock):
    """A clock that only moves when told to."""

    def __init__(self, start: datetime) -> None:
        self._now = require_aware(start, "start")

    def now(self) -> datetime:
        return self._now

    def set(self, when: datetime) -> datetime:
        self._now = require_aware(when, "when")
        return self._now

    def advance(self, **delta: float) -> datetime:
        self._now = self._now + timedelta(**delta)
        return self._now


def require_aware(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime):
        raise ValidationError(f"{field} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValidationError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


def month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    """Half-open ``[start, end)`` bounds of a calendar month in UTC."""
    if not 1 <= month <= 12:
        raise ValidationError("month must be 1..12")
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    return start, end


def parse_month(text: str) -> tuple[datetime, datetime]:
    try:
        year_s, month_s = text.split("-")
        return month_bounds(int(year_s), int(month_s))
    except ValueError as exc:
        raise ValidationError(f"bad month {text!r}, expected YYYY-MM") from exc


def to_iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def from_iso(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)
