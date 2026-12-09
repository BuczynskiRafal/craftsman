"""Clocks.

Code never calls ``time.time()`` directly: it asks the :class:`Clock` it was given, so tests run
on a :class:`ManualClock` and the daemon on the :class:`SystemClock` (CONTRIBUTING.md, "Time").
"""

from __future__ import annotations

import time


def sleep_ms(ms: int) -> None:
    """Block for ``ms`` milliseconds."""
    time.sleep(ms / 1000)


class Clock:
    """Source of the current time."""

    def now_ms(self) -> int:
        """Milliseconds since the epoch (UTC). Every timestamp metricsd stores comes from here."""
        raise NotImplementedError

    def time(self) -> float:
        """Seconds since the epoch as a float, like ``time.time()``; for measuring elapsed time."""
        return self.now_ms() / 1000


class SystemClock(Clock):
    """The real wall clock."""

    def now_ms(self) -> int:
        return time.time_ns() // 1_000_000

    def time(self) -> float:
        return time.time()


class ManualClock(Clock):
    """A clock that only moves when told to. Used by tests and when replaying recorded data."""

    def __init__(self, start_ms: int = 0) -> None:
        self._now_ms = int(start_ms)

    def now_ms(self) -> int:
        return self._now_ms

    def advance(self, ms: int) -> None:
        """Move the clock forward by ``ms`` milliseconds."""
        if ms < 0:
            raise ValueError("a clock cannot go backwards")
        self._now_ms += int(ms)

    def set(self, ms: int) -> None:
        """Jump to ``ms``; it must not be earlier than the current time."""
        if ms < self._now_ms:
            raise ValueError("a clock cannot go backwards")
        self._now_ms = int(ms)
