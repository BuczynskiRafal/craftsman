import unittest
from datetime import datetime, timedelta, timezone

from authsvc import clock
from authsvc.errors import ValidationError


class ClockTest(unittest.TestCase):
    def test_to_iso_is_utc_with_offset(self):
        moment = datetime(2026, 5, 1, 14, 0, tzinfo=timezone(timedelta(hours=2)))
        self.assertEqual(clock.to_iso(moment), "2026-05-01T12:00:00+00:00")

    def test_naive_is_utc(self):
        self.assertEqual(clock.to_iso(datetime(2026, 5, 1, 12, 0)), "2026-05-01T12:00:00+00:00")
        self.assertEqual(clock.ensure_utc(datetime(2026, 5, 1, 12, 0)).tzinfo, clock.UTC)

    def test_round_trip(self):
        moment = datetime(2026, 5, 1, 12, 0, 7, tzinfo=clock.UTC)
        self.assertEqual(clock.from_iso(clock.to_iso(moment)), moment)
        self.assertIsNone(clock.from_iso_or_none(None))

    def test_epoch_round_trip(self):
        moment = datetime(2026, 5, 1, 12, 0, 7, tzinfo=clock.UTC)
        self.assertEqual(clock.to_epoch(moment), 1777636807)
        self.assertEqual(clock.from_epoch(clock.to_epoch(moment)), moment)
        self.assertEqual(clock.from_epoch(0), datetime(1970, 1, 1, tzinfo=clock.UTC))
        self.assertIsNone(clock.from_epoch_or_none(None))

    def test_epoch_of_other_offset(self):
        moment = datetime(2026, 5, 1, 14, 0, 7, tzinfo=timezone(timedelta(hours=2)))
        self.assertEqual(clock.to_epoch(moment), 1777636807)

    def test_fixed_clock_moves_only_when_told(self):
        c = clock.FixedClock(datetime(2026, 1, 1, tzinfo=clock.UTC))
        self.assertEqual(c.now(), c.now())
        c.advance(hours=1)
        self.assertEqual(c.now(), datetime(2026, 1, 1, 1, tzinfo=clock.UTC))
        c.set(datetime(2027, 1, 1))
        self.assertEqual(c.now().tzinfo, clock.UTC)

    def test_parse_user_time(self):
        self.assertEqual(clock.parse_user_time("2026-02-03"), datetime(2026, 2, 3, tzinfo=clock.UTC))
        self.assertEqual(clock.parse_user_time("2026-02-03T10:00:00+01:00"), datetime(2026, 2, 3, 9, tzinfo=clock.UTC))
        with self.assertRaises(ValidationError):
            clock.parse_user_time("yesterday")

    def test_parse_duration(self):
        self.assertEqual(clock.parse_duration("30m"), timedelta(minutes=30))
        self.assertEqual(clock.parse_duration("2w"), timedelta(weeks=2))
        for bad in ("", "5", "0d", "-1d", "3y"):
            with self.assertRaises(ValidationError, msg=bad):
                clock.parse_duration(bad)


if __name__ == "__main__":
    unittest.main()
