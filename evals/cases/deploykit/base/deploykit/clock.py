"""Time source.

All timestamps in deploykit are float seconds since the epoch (UTC). Code never calls
time.time() or time.sleep() directly: it receives a Clock, so tests can use FixedClock.
"""

import calendar
import time

RELEASE_ID_FORMAT = "%Y%m%d%H%M%S"
ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class Clock:
    """The real clock."""

    def now(self):
        """Seconds since the epoch."""
        return time.time()

    def monotonic(self):
        """Seconds from an arbitrary origin; only differences are meaningful."""
        return time.monotonic()

    def sleep(self, seconds):
        if seconds > 0:
            time.sleep(seconds)


class FixedClock(Clock):
    """A clock that only moves when told to (or when sleep() is called)."""

    def __init__(self, start=1_767_225_600.0):
        self._now = float(start)
        self._mono = 0.0
        self.sleeps = []

    def now(self):
        return self._now

    def monotonic(self):
        return self._mono

    def advance(self, seconds):
        self._now += seconds
        self._mono += seconds

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.advance(max(seconds, 0))


def release_id(ts):
    """The release id for a deploy started at ``ts``: UTC, sortable, second precision."""
    return time.strftime(RELEASE_ID_FORMAT, time.gmtime(ts))


def parse_release_id(text):
    """The epoch seconds a release id stands for; ValueError if it is not one."""
    return float(calendar.timegm(time.strptime(text, RELEASE_ID_FORMAT)))


def iso(ts):
    """UTC ISO 8601 with a trailing Z, second precision."""
    return time.strftime(ISO_FORMAT, time.gmtime(ts))


def parse_iso(text):
    return float(calendar.timegm(time.strptime(text, ISO_FORMAT)))
