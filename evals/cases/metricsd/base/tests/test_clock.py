import time
import unittest

from metricsd.clock import ManualClock, SystemClock


class ClockTests(unittest.TestCase):
    def test_manual_clock_moves_only_when_told(self) -> None:
        clock = ManualClock(100.0)
        self.assertEqual(clock.time(), 100.0)
        clock.advance(5)
        self.assertEqual(clock.time(), 105.0)
        clock.set(200)
        self.assertEqual(clock.time(), 200.0)

    def test_manual_clock_cannot_go_backwards(self) -> None:
        clock = ManualClock(100.0)
        with self.assertRaises(ValueError):
            clock.advance(-1)
        with self.assertRaises(ValueError):
            clock.set(50)

    def test_system_clock_is_close_to_time(self) -> None:
        self.assertLess(abs(SystemClock().time() - time.time()), 5)


if __name__ == "__main__":
    unittest.main()
