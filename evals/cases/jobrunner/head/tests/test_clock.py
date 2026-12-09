import threading
import unittest

from jobrunner.clock import FakeClock, SystemClock


class ClockTests(unittest.TestCase):
    def test_fake_clock(self) -> None:
        clock = FakeClock(100.0)
        clock.sleep(2.5)
        clock.advance(0.5)
        self.assertEqual((clock.now(), clock.monotonic()), (103.0, 3.0))
        self.assertEqual(clock.sleeps, [2.5])
        with self.assertRaises(ValueError):
            clock.advance(-1)

    def test_fake_clock_from_threads(self) -> None:
        clock = FakeClock(0.0)

        def tick() -> None:
            for _ in range(200):
                clock.sleep(0.5)

        threads = [threading.Thread(target=tick) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(clock.now(), 500.0)
        self.assertEqual(clock.monotonic(), 500.0)
        self.assertEqual(len(clock.sleeps), 1000)

    def test_system_clock(self) -> None:
        clock = SystemClock()
        before = clock.monotonic()
        clock.sleep(0)
        self.assertGreaterEqual(clock.monotonic(), before)
        self.assertGreater(clock.now(), 1_600_000_000)
