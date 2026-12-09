"""Step timings of a deploy, as recorded in the release manifest.

All values are milliseconds (float, one decimal), measured on the clock's monotonic time.
"""


class Stopwatch:
    def __init__(self, clock):
        self.clock = clock
        self.started = clock.monotonic()
        self._last = self.started
        self._laps = {}

    def lap(self, name):
        """Record the time since the previous lap (or the start) under ``name``."""
        now = self.clock.monotonic()
        self._laps[name] = self._laps.get(name, 0.0) + _ms(now - self._last)
        self._last = now
        return self._laps[name]

    def laps(self):
        return dict(self._laps)

    def elapsed(self):
        """Time since the stopwatch was started."""
        return _ms(self.clock.monotonic() - self.started)


def _ms(seconds):
    return round(seconds * 1000.0, 1)
