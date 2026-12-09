"""Time handling.

Invariants (relied on by permissions, api_keys, audit and storage):

* Every timestamp inside docshare is a timezone-aware datetime in UTC.
* Nothing calls ``datetime.now()`` / ``datetime.utcnow()`` directly. The service
  owns an injected clock (``DocService.clock``); always ask it for the time so tests
  can freeze and advance it.
* Datetimes that cross the public API are passed through ``require_aware`` which
  rejects naive values with ``ValidationError`` and normalizes to UTC.
* Expiry is exclusive of the deadline: something that ``expires_at`` T is no longer
  valid *at* T. Always use ``is_expired`` instead of comparing by hand, so every
  credential type agrees on the boundary.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .errors import ValidationError

UTC = timezone.utc


class SystemClock:
    """Production clock."""

    def now(self) -> datetime:
        return datetime.now(UTC)


class FrozenClock:
    """Deterministic clock for tests and simulations."""

    def __init__(self, start: datetime | None = None) -> None:
        if start is None:
            start = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)
        self._now = require_aware(start, "start")

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta | None = None, **kwargs: float) -> datetime:
        step = delta if delta is not None else timedelta(**kwargs)
        if step < timedelta(0):
            raise ValueError("FrozenClock cannot go backwards")
        self._now = self._now + step
        return self._now

    def set(self, moment: datetime) -> datetime:
        self._now = require_aware(moment, "moment")
        return self._now


def require_aware(value: object, field: str) -> datetime:
    """Validate an API-supplied datetime and return it normalized to UTC."""
    if not isinstance(value, datetime):
        raise ValidationError(f"{field} must be a datetime")
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValidationError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def is_expired(expires_at: datetime | None, now: datetime) -> bool:
    """True when ``expires_at`` is set and ``now`` has reached it (deadline exclusive)."""
    return expires_at is not None and now >= expires_at


def earliest(*moments: datetime | None) -> datetime | None:
    """The earliest non-None moment, or None. Used to combine validity windows."""
    present = [m for m in moments if m is not None]
    return min(present) if present else None


def isoformat_z(moment: datetime) -> str:
    """Render an aware datetime as ``YYYY-MM-DDTHH:MM:SS[.ffffff]Z``."""
    if moment.tzinfo is None:
        raise ValueError("refusing to format a naive datetime")
    text = moment.astimezone(UTC).replace(tzinfo=None).isoformat()
    return text + "Z"


def parse_iso_z(text: str) -> datetime:
    """Inverse of ``isoformat_z``."""
    if not text.endswith("Z"):
        raise ValueError(f"timestamp must end with Z: {text!r}")
    return datetime.fromisoformat(text[:-1]).replace(tzinfo=UTC)
