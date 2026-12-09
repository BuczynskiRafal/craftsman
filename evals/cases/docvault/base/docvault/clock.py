"""Clocks.

Nothing in docvault calls ``time.time()`` directly: every component that needs the current time
receives a clock, so tests can use :class:`FixedClock` and move time forward explicitly.
Timestamps are stored as ISO 8601 UTC strings (``2026-03-01T12:00:00Z``), which sort correctly as
text; session expiry uses float epoch seconds.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class SystemClock:
    """The real clock."""

    def now(self) -> float:
        return time.time()

    def iso(self) -> str:
        return to_iso(self.now())


class FixedClock:
    """A clock that only moves when told to."""

    def __init__(self, start: float = 1_767_225_600.0) -> None:  # 2026-01-01T00:00:00Z
        self._now = float(start)

    def now(self) -> float:
        return self._now

    def iso(self) -> str:
        return to_iso(self._now)

    def advance(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("a clock does not go backwards")
        self._now += seconds


def to_iso(epoch: float) -> str:
    """ISO 8601 UTC text for epoch seconds, without fractions."""
    return datetime.fromtimestamp(int(epoch), tz=timezone.utc).strftime(ISO_FORMAT)


def parse_iso(text: str) -> float:
    """Epoch seconds for a timestamp written by :func:`to_iso`."""
    try:
        parsed = datetime.strptime(text, ISO_FORMAT)
    except (TypeError, ValueError):
        raise ValueError(f"not an ISO timestamp: {text!r}") from None
    return parsed.replace(tzinfo=timezone.utc).timestamp()


def days_ago_iso(clock, days: int) -> str:
    """ISO text for ``days`` days before the clock's now."""
    return to_iso(clock.now() - days * 86400)
