"""Clocks.

Code never calls ``time.time()`` directly: it asks the :class:`Clock` it was given, so tests run
on a :class:`ManualClock` and the daemon on the :class:`SystemClock` (CONTRIBUTING.md, "Time").
"""

from __future__ import annotations

import time


class Clock:
    """Source of the current time."""

    def time(self) -> float:
        """Seconds since the epoch, like ``time.time()``."""
        raise NotImplementedError


class SystemClock(Clock):
    """The real wall clock."""

    def time(self) -> float:
        return time.time()


class ManualClock(Clock):
    """A clock that only moves when told to. Used by tests and when replaying recorded data."""

    def __init__(self, start: float = 0.0) -> None:
        self._now = float(start)

    def time(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        """Move the clock forward by ``seconds``."""
        if seconds < 0:
            raise ValueError("a clock cannot go backwards")
        self._now += seconds

    def set(self, ts: float) -> None:
        """Jump to ``ts``; it must not be earlier than the current time."""
        if ts < self._now:
            raise ValueError("a clock cannot go backwards")
        self._now = float(ts)
