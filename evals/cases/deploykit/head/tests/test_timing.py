import unittest

from deploykit.clock import FixedClock
from deploykit.timing import Stopwatch


class StopwatchTests(unittest.TestCase):
    def test_laps_and_elapsed_in_milliseconds(self):
        clock = FixedClock()
        watch = Stopwatch(clock)
        clock.advance(1.5)
        self.assertEqual(watch.lap("build"), 1500.0)
        clock.advance(0.25)
        watch.lap("install")
        clock.advance(0.25)
        watch.lap("install")
        self.assertEqual(watch.laps(), {"build": 1500.0, "install": 500.0})
        self.assertEqual(watch.elapsed(), 2000.0)

    def test_laps_is_a_copy(self):
        watch = Stopwatch(FixedClock())
        watch.laps()["x"] = 1
        self.assertEqual(watch.laps(), {})


if __name__ == "__main__":
    unittest.main()
