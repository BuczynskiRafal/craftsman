"""Clocks.

Nothing in jobrunner calls ``time.time()`` or ``time.sleep()`` directly: every component takes a
:class:`Clock` so the tests can run retries, backoff and stale-lock detection without sleeping.
``now()`` is wall-clock time (epoch seconds, used for timestamps that are stored or shown) and
``monotonic()`` is for measuring durations and intervals.
"""

from __future__ import annotations

import threading
import time


class Clock:
    """Interface of a clock. All values are seconds as floats."""

    def now(self) -> float:
        raise NotImplementedError

    def monotonic(self) -> float:
        raise NotImplementedError

    def sleep(self, seconds: float) -> None:
        raise NotImplementedError


class SystemClock(Clock):
    """The real clock."""

    def now(self) -> float:
        return time.time()

    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


class FakeClock(Clock):
    """A clock for tests: time only moves when ``sleep`` or ``advance`` is called.

    ``now`` and ``monotonic`` move together; ``sleeps`` records every requested sleep so tests can
    assert on backoff delays. The clock may be shared by the worker threads of an executor: every
    method holds the clock's lock, so ``now`` and ``monotonic`` never disagree.
    """

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self._lock = threading.RLock()
        self._now = float(start)
        self._mono = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        with self._lock:
            return self._now

    def monotonic(self) -> float:
        with self._lock:
            return self._mono

    def sleep(self, seconds: float) -> None:
        with self._lock:
            self.sleeps.append(seconds)
            self.advance(seconds)

    def advance(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("a clock cannot go backwards")
        with self._lock:
            self._now += seconds
            self._mono += seconds
