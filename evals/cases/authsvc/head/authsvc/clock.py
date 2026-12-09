"""Time handling.

Every module gets its time from an injected :class:`Clock` so that tests can move time forward
without sleeping. Stored timestamps are ISO-8601 strings in UTC with an explicit ``+00:00`` offset,
produced by :func:`to_iso`, except expiry columns, which hold integer seconds since the Unix epoch
(:func:`to_epoch`) so that they compare and index as numbers. Datetimes without a time zone that
come from outside (CSV imports, command line arguments, legacy data) are taken to be UTC.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .errors import ValidationError

UTC = timezone.utc


class Clock:
    """Source of the current time. Subclasses return aware datetimes in UTC."""

    def now(self) -> datetime:  # pragma: no cover - interface
        raise NotImplementedError


class SystemClock(Clock):
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock(Clock):
    """A clock that only moves when told to; used by tests and by the importer dry run."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = ensure_utc(start or datetime(2026, 1, 1, 12, 0, tzinfo=UTC))

    def now(self) -> datetime:
        return self._now

    def advance(self, **delta: float) -> datetime:
        self._now = self._now + timedelta(**delta)
        return self._now

    def set(self, moment: datetime) -> None:
        self._now = ensure_utc(moment)


def ensure_utc(moment: datetime) -> datetime:
    """``moment`` as an aware UTC datetime; a naive value is taken to be UTC already."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def to_iso(moment: datetime) -> str:
    """The storage form of ``moment``: ISO-8601, seconds precision, UTC, explicit offset."""
    return ensure_utc(moment).isoformat(timespec="seconds")


def from_iso(text: str) -> datetime:
    """Parse a stored timestamp (see :func:`to_iso`) back into an aware UTC datetime."""
    return ensure_utc(datetime.fromisoformat(text))


def from_iso_or_none(text: str | None) -> datetime | None:
    return None if text is None else from_iso(text)


def to_epoch(moment: datetime) -> int:
    """The storage form of an expiry: whole seconds since the Unix epoch."""
    return int(moment.astimezone(UTC).timestamp())


def from_epoch(seconds: int) -> datetime:
    """Read an expiry column (see :func:`to_epoch`) back into an aware UTC datetime."""
    return datetime.fromtimestamp(int(seconds), UTC)


def from_epoch_or_none(seconds: int | None) -> datetime | None:
    return None if seconds is None else from_epoch(seconds)


def parse_user_time(text: str) -> datetime:
    """Parse a time typed by a person: ``YYYY-MM-DD`` or a full ISO timestamp, UTC unless stated."""
    value = text.strip()
    try:
        if len(value) == 10:
            return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)
        return ensure_utc(datetime.fromisoformat(value))
    except ValueError as exc:
        raise ValidationError(f"not a date or time: {text!r}") from exc


def parse_duration(text: str) -> timedelta:
    """Parse ``30m``, ``12h``, ``7d`` or ``2w`` into a timedelta."""
    units = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks"}
    value = text.strip().lower()
    if len(value) < 2 or value[-1] not in units or not value[:-1].isdigit():
        raise ValidationError(f"not a duration: {text!r} (use e.g. 30m, 12h, 7d, 2w)")
    amount = int(value[:-1])
    if amount <= 0:
        raise ValidationError(f"duration must be positive: {text!r}")
    return timedelta(**{units[value[-1]]: amount})
