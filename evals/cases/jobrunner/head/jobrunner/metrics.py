"""Counters and timers of a run.

Counter names used by the executor: ``jobs.started``, ``jobs.succeeded``, ``jobs.failed``,
``jobs.skipped``, ``jobs.cancelled`` and ``job.retries``. Timer ``job.duration`` holds the
duration of every attempt, in seconds.

A :class:`Metrics` object does no locking of its own. It belongs to the executor of one run, and
code that shares one between threads must hold a lock around every call.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TimerStats:
    count: int
    total: float
    minimum: float
    maximum: float

    @property
    def mean(self) -> float:
        return self.total / self.count if self.count else 0.0


class Metrics:
    def __init__(self) -> None:
        self._counters: dict[str, int] = {}
        self._timers: dict[str, list[float]] = {}

    def incr(self, name: str, value: int = 1) -> None:
        self._counters[name] = self.counter(name) + value

    def counter(self, name: str) -> int:
        return self._counters.get(name, 0)

    def observe(self, name: str, seconds: float) -> None:
        self._timers.setdefault(name, []).append(float(seconds))

    def timer(self, name: str) -> TimerStats:
        values = self._timers.get(name, [])
        if not values:
            return TimerStats(0, 0.0, 0.0, 0.0)
        return TimerStats(len(values), sum(values), min(values), max(values))

    def snapshot(self) -> dict[str, Any]:
        """A JSON-ready copy: counters, and count/total/min/max/mean of every timer."""
        timers = {}
        for name in sorted(self._timers):
            stats = self.timer(name)
            timers[name] = {
                "count": stats.count,
                "total": round(stats.total, 6),
                "min": round(stats.minimum, 6),
                "max": round(stats.maximum, 6),
                "mean": round(stats.mean, 6),
            }
        return {"counters": dict(sorted(self._counters.items())), "timers": timers}

    def merge(self, other: "Metrics") -> None:
        for name, value in other._counters.items():
            self.incr(name, value)
        for name, values in other._timers.items():
            self._timers.setdefault(name, []).extend(values)


def format_metrics(snapshot: dict[str, Any]) -> str:
    lines = [f"{name}: {value}" for name, value in snapshot.get("counters", {}).items()]
    for name, stats in snapshot.get("timers", {}).items():
        lines.append(f"{name}: n={stats['count']} mean={stats['mean']:.3f}s max={stats['max']:.3f}s")
    return "\n".join(lines)
