"""Injectable clocks: code that needs "today" takes a clock instead of calling date.today()."""

from __future__ import annotations

import datetime as dt


class SystemClock:
    """The real calendar date, in UTC so that every server bills the same day."""

    def today(self) -> dt.date:
        return dt.datetime.now(dt.timezone.utc).date()


class FixedClock:
    """A clock for tests: returns a fixed date that can be moved forward."""

    def __init__(self, day: dt.date) -> None:
        self.day = day

    def today(self) -> dt.date:
        return self.day

    def advance(self, days: int = 1) -> dt.date:
        self.day = self.day + dt.timedelta(days=days)
        return self.day


def parse_date(text: str) -> dt.date:
    """Parse an ISO date (YYYY-MM-DD); raises ValueError otherwise."""
    return dt.date.fromisoformat(text.strip())
