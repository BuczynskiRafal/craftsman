"""Injected time sources.

Nothing in ``syncer`` reads ``time.time``/``time.monotonic`` or calls ``time.sleep`` directly:
``SyncClient`` takes a ``clock`` and a ``sleeper`` so tests can drive time with ``FakeClock`` and
``FakeSleeper``.

Units (see docs/ARCHITECTURE.md, "Units"):

* ``Clock.monotonic_ms()`` returns integer **milliseconds**; every duration in settings and
  records is integer milliseconds.
* ``Sleeper.sleep(seconds)`` takes **seconds** as a float, exactly like ``time.sleep``. Convert
  with ``ms_to_seconds`` at the call site; never pass a millisecond value to ``sleep``.
* Transport calls take ``timeout_s`` (seconds, float), also converted with ``ms_to_seconds``.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone


def ms_to_seconds(ms: int) -> float:
    """Convert a millisecond duration from settings into seconds for sleep/timeout APIs."""
    if isinstance(ms, bool) or not isinstance(ms, int):
        raise TypeError(f"milliseconds must be int, got {type(ms).__name__}")
    if ms < 0:
        raise ValueError("negative duration")
    return ms / 1000.0


def seconds_to_ms(seconds: float) -> int:
    """Convert seconds into whole milliseconds (rounded half up)."""
    if seconds < 0:
        raise ValueError("negative duration")
    return int(seconds * 1000 + 0.5)


class Clock:
    """Interface: a monotonic millisecond counter and the current UTC wall time."""

    def monotonic_ms(self) -> int:  # pragma: no cover - interface
        raise NotImplementedError

    def now_utc(self) -> datetime:  # pragma: no cover - interface
        raise NotImplementedError


class SystemClock(Clock):
    def monotonic_ms(self) -> int:
        return int(time.monotonic() * 1000)

    def now_utc(self) -> datetime:
        return datetime.now(timezone.utc)


class FakeClock(Clock):
    """Manually driven clock for tests. Starts at ``start_ms`` / ``start_utc``."""

    def __init__(self, start_ms: int = 0, start_utc: datetime | None = None) -> None:
        self._ms = start_ms
        self._start_ms = start_ms
        self._start_utc = start_utc or datetime(2030, 1, 1, tzinfo=timezone.utc)
        if self._start_utc.tzinfo is None:
            raise ValueError("start_utc must be timezone-aware")

    def monotonic_ms(self) -> int:
        return self._ms

    def now_utc(self) -> datetime:
        return self._start_utc + timedelta(milliseconds=self._ms - self._start_ms)

    def advance_ms(self, ms: int) -> None:
        if ms < 0:
            raise ValueError("time does not go backwards")
        self._ms += ms


class Sleeper:
    """Interface: block for ``seconds`` (float), like ``time.sleep``."""

    def sleep(self, seconds: float) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class SystemSleeper(Sleeper):
    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


class FakeSleeper(Sleeper):
    """Records requested sleeps (in seconds) and, when given a FakeClock, advances it."""

    def __init__(self, clock: FakeClock | None = None) -> None:
        self.calls: list[float] = []
        self._clock = clock

    def sleep(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("negative sleep")
        self.calls.append(seconds)
        if self._clock is not None:
            self._clock.advance_ms(seconds_to_ms(seconds))

    @property
    def total_seconds(self) -> float:
        return sum(self.calls)
