import time
import unittest
from unittest import mock

from metricsd.clock import ManualClock, SystemClock, sleep_ms


class ClockTests(unittest.TestCase):
    def test_manual_clock_moves_only_when_told(self) -> None:
        clock = ManualClock(100_000)
        self.assertEqual(clock.now_ms(), 100_000)
        clock.advance(5_000)
        self.assertEqual(clock.now_ms(), 105_000)
        clock.set(200_000)
        self.assertEqual(clock.now_ms(), 200_000)

    def test_manual_clock_time_is_seconds(self) -> None:
        clock = ManualClock(1_500)
        self.assertEqual(clock.time(), 1.5)

    def test_manual_clock_cannot_go_backwards(self) -> None:
        clock = ManualClock(100_000)
        with self.assertRaises(ValueError):
            clock.advance(-1)
        with self.assertRaises(ValueError):
            clock.set(50_000)

    def test_system_clock_is_close_to_time(self) -> None:
        clock = SystemClock()
        self.assertLess(abs(clock.now_ms() - time.time() * 1000), 5000)
        self.assertLess(abs(clock.time() - time.time()), 5)
        self.assertIsInstance(clock.now_ms(), int)

    def test_sleep_ms_takes_milliseconds(self) -> None:
        with mock.patch("metricsd.clock.time.sleep") as sleep:
            sleep_ms(250)
        sleep.assert_called_once_with(0.25)


if __name__ == "__main__":
    unittest.main()
