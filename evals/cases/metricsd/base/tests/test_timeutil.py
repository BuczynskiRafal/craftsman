import time
import unittest

from metricsd.errors import ParseError
from metricsd.timeutil import (
    format_duration,
    format_timestamp,
    parse_duration,
    parse_time_arg,
    parse_timestamp,
)


class ParseDurationTests(unittest.TestCase):
    def test_units(self) -> None:
        self.assertEqual(parse_duration("90s"), 90)
        self.assertEqual(parse_duration("5m"), 300)
        self.assertEqual(parse_duration("2h"), 7200)
        self.assertEqual(parse_duration("1d"), 86400)
        self.assertEqual(parse_duration("1w"), 604800)
        self.assertAlmostEqual(parse_duration("250ms"), 0.25)

    def test_compound(self) -> None:
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("1m30s"), 90)

    def test_bare_number_is_seconds(self) -> None:
        self.assertEqual(parse_duration("42"), 42)
        self.assertEqual(parse_duration(" 1.5 "), 1.5)

    def test_rejects_bad_text(self) -> None:
        for text in ("", "5x", "m5", "1h 30m", "-5m", "-3", "inf", "h"):
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_duration(text)


class FormatDurationTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        for text in ("5m", "1h30m", "2d", "45s", "1w"):
            with self.subTest(text=text):
                self.assertEqual(format_duration(parse_duration(text)), text)

    def test_zero_and_fractions(self) -> None:
        self.assertEqual(format_duration(0), "0s")
        self.assertEqual(format_duration(0.25), "250ms")

    def test_negative_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            format_duration(-1)


class ParseTimestampTests(unittest.TestCase):
    def test_number_of_seconds(self) -> None:
        self.assertEqual(parse_timestamp("1700000000"), 1_700_000_000.0)
        self.assertEqual(parse_timestamp("1700000000.25"), 1_700_000_000.25)

    def test_local_date_and_time(self) -> None:
        expected = time.mktime(time.strptime("2024-03-01 12:30:00", "%Y-%m-%d %H:%M:%S"))
        self.assertEqual(parse_timestamp("2024-03-01 12:30:00"), expected)
        self.assertEqual(parse_timestamp("2024-03-01T12:30:00"), expected)
        self.assertEqual(parse_timestamp("2024-03-01T12:30"), expected)

    def test_date_only_is_midnight(self) -> None:
        expected = time.mktime(time.strptime("2024-03-01", "%Y-%m-%d"))
        self.assertEqual(parse_timestamp("2024-03-01"), expected)

    def test_rejects_bad_text(self) -> None:
        for text in ("", "yesterday", "2024/03/01", "nan", "12:00", "1e400"):
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_timestamp(text)


class TimeArgTests(unittest.TestCase):
    NOW = 1_700_000_000.0

    def test_now(self) -> None:
        self.assertEqual(parse_time_arg("now", self.NOW), self.NOW)

    def test_relative(self) -> None:
        self.assertEqual(parse_time_arg("now-1h", self.NOW), self.NOW - 3600)
        self.assertEqual(parse_time_arg("now+5m", self.NOW), self.NOW + 300)
        self.assertEqual(parse_time_arg("now - 30s", self.NOW), self.NOW - 30)

    def test_absolute(self) -> None:
        self.assertEqual(parse_time_arg("1600000000", self.NOW), 1_600_000_000.0)

    def test_bad_relative(self) -> None:
        with self.assertRaises(ParseError):
            parse_time_arg("now-soon", self.NOW)


class FormatTimestampTests(unittest.TestCase):
    def test_round_trip_through_local_time(self) -> None:
        ts = parse_timestamp("2024-03-01 12:30:15")
        self.assertEqual(format_timestamp(ts), "2024-03-01 12:30:15")


if __name__ == "__main__":
    unittest.main()
