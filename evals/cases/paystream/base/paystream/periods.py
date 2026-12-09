"""Billing periods.

A ``Period`` includes its start date and excludes its end date, so consecutive periods share a
boundary date and ``length_days`` is simply ``(end - start).days``.
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass

INTERVALS = ("month", "year")


@dataclass(frozen=True)
class Period:
    start: dt.date
    end: dt.date

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError(f"empty period {self.start}..{self.end}")

    @property
    def length_days(self) -> int:
        return (self.end - self.start).days

    def contains(self, day: dt.date) -> bool:
        return self.start <= day < self.end

    def to_dict(self) -> dict[str, str]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat()}

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "Period":
        return cls(dt.date.fromisoformat(data["start"]), dt.date.fromisoformat(data["end"]))


def add_months(day: dt.date, months: int, anchor_day: int | None = None) -> dt.date:
    """``day`` moved by ``months`` months, clamped to the end of shorter months.

    ``anchor_day`` keeps a subscription that started on the 31st on the last day of each month
    instead of drifting to the 28th after February.
    """
    target = anchor_day or day.day
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last = calendar.monthrange(year, month)[1]
    return dt.date(year, month, min(target, last))


def period_starting(start: dt.date, interval: str, anchor_day: int | None = None) -> Period:
    """The billing period of ``interval`` that starts on ``start``."""
    if interval not in INTERVALS:
        raise ValueError(f"unknown interval {interval!r}")
    months = 1 if interval == "month" else 12
    return Period(start, add_months(start, months, anchor_day))


def next_period(period: Period, interval: str, anchor_day: int | None = None) -> Period:
    """The period right after ``period``."""
    return period_starting(period.end, interval, anchor_day)


def days_between(start: dt.date, end: dt.date) -> int:
    """Number of whole days from ``start`` up to, not including, ``end``."""
    return (end - start).days


def day_count(first: dt.date, last: dt.date) -> int:
    """Number of calendar days from ``first`` to ``last``, both included.

    For ranges written with their last day, as on invoices: "Mar 1 to Mar 31" is 31 days.
    """
    return (last - first).days + 1
