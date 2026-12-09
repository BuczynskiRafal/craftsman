import unittest

from deploykit import clock


class ClockTests(unittest.TestCase):
    def test_release_id_is_utc_and_sortable(self):
        self.assertEqual(clock.release_id(0), "19700101000000")
        self.assertEqual(clock.release_id(1_767_225_600), "20260101000000")
        self.assertLess(clock.release_id(100), clock.release_id(101))

    def test_parse_release_id_round_trips(self):
        ts = 1_767_225_659.0
        self.assertEqual(clock.parse_release_id(clock.release_id(ts)), ts)
        with self.assertRaises(ValueError):
            clock.parse_release_id("not-an-id")

    def test_iso(self):
        self.assertEqual(clock.iso(1_767_225_600), "2026-01-01T00:00:00Z")
        self.assertEqual(clock.parse_iso("2026-01-01T00:00:00Z"), 1_767_225_600.0)

    def test_fixed_clock_advances_on_sleep(self):
        c = clock.FixedClock(100.0)
        c.sleep(2.5)
        self.assertEqual(c.now(), 102.5)
        self.assertEqual(c.monotonic(), 2.5)
        self.assertEqual(c.sleeps, [2.5])
        c.advance(1)
        self.assertEqual(c.now(), 103.5)

    def test_real_clock_is_monotonic(self):
        c = clock.Clock()
        a = c.monotonic()
        self.assertGreaterEqual(c.monotonic(), a)
        c.sleep(0)


if __name__ == "__main__":
    unittest.main()
