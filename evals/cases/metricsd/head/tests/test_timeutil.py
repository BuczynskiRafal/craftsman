import unittest

from metricsd.errors import ParseError
from metricsd.timeutil import (
    SECONDS_CUTOFF,
    format_duration,
    format_timestamp,
    ms_to_datetime,
    parse_duration,
    parse_time_arg,
    parse_timestamp,
)
from tests.helpers import DAY, HOUR, MINUTE, SECOND

MARCH_1 = 1_709_294_400_000  # 2024-03-01T12:00:00Z


class ParseDurationTests(unittest.TestCase):
    def test_units(self) -> None:
        self.assertEqual(parse_duration("90s"), 90 * SECOND)
        self.assertEqual(parse_duration("5m"), 5 * MINUTE)
        self.assertEqual(parse_duration("2h"), 2 * HOUR)
        self.assertEqual(parse_duration("1d"), DAY)
        self.assertEqual(parse_duration("1w"), 7 * DAY)
        self.assertEqual(parse_duration("250ms"), 250)

    def test_compound(self) -> None:
        self.assertEqual(parse_duration("1h30m"), 90 * MINUTE)
        self.assertEqual(parse_duration("1m30s"), 90 * SECOND)
        self.assertEqual(parse_duration("1s500ms"), 1500)

    def test_bare_number_is_seconds(self) -> None:
        self.assertEqual(parse_duration("42"), 42 * SECOND)
        self.assertEqual(parse_duration(" 1.5 "), 1500)

    def test_result_is_an_int(self) -> None:
        self.assertIsInstance(parse_duration("1.5s"), int)
        self.assertIsInstance(parse_duration("2"), int)

    def test_rejects_bad_text(self) -> None:
        for text in ("", "5x", "m5", "1h 30m", "-5m", "-3", "inf", "h"):
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_duration(text)


class FormatDurationTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        for text in ("5m", "1h30m", "2d", "45s", "1w", "250ms", "1s500ms"):
            with self.subTest(text=text):
                self.assertEqual(format_duration(parse_duration(text)), text)

    def test_zero(self) -> None:
        self.assertEqual(format_duration(0), "0s")

    def test_negative_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            format_duration(-1)


class ParseTimestampTests(unittest.TestCase):
    def test_seconds_and_milliseconds(self) -> None:
        self.assertEqual(parse_timestamp("1709294400"), MARCH_1)
        self.assertEqual(parse_timestamp("1709294400.25"), MARCH_1 + 250)
        self.assertEqual(parse_timestamp("1709294400000"), MARCH_1)
        self.assertEqual(parse_timestamp("1709294400250"), MARCH_1 + 250)

    def test_cutoff_between_seconds_and_milliseconds(self) -> None:
        self.assertEqual(parse_timestamp(str(SECONDS_CUTOFF - 1)), (SECONDS_CUTOFF - 1) * 1000)
        self.assertEqual(parse_timestamp(str(SECONDS_CUTOFF)), SECONDS_CUTOFF)

    def test_iso_utc(self) -> None:
        self.assertEqual(parse_timestamp("2024-03-01T12:00:00Z"), MARCH_1)
        self.assertEqual(parse_timestamp("2024-03-01 12:00:00Z"), MARCH_1)
        self.assertEqual(parse_timestamp("2024-03-01T12:00Z"), MARCH_1)
        self.assertEqual(parse_timestamp("2024-03-01T12:00:00.25Z"), MARCH_1 + 250)

    def test_iso_with_offset(self) -> None:
        self.assertEqual(parse_timestamp("2024-03-01T13:00:00+01:00"), MARCH_1)
        self.assertEqual(parse_timestamp("2024-03-01T07:30:00-0430"), MARCH_1)

    def test_result_is_an_int(self) -> None:
        self.assertIsInstance(parse_timestamp("2024-03-01T12:00:00Z"), int)
        self.assertIsInstance(parse_timestamp("1709294400.5"), int)

    def test_rejects_bad_text(self) -> None:
        bad = ("", "yesterday", "2024/03/01", "nan", "12:00", "1e400", "2024-03-01T12:00:00+25:00", "2024-03-01T12")
        for text in bad:
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_timestamp(text)


class TimeArgTests(unittest.TestCase):
    NOW = 1_700_000_000_000

    def test_now(self) -> None:
        self.assertEqual(parse_time_arg("now", self.NOW), self.NOW)

    def test_relative(self) -> None:
        self.assertEqual(parse_time_arg("now-1h", self.NOW), self.NOW - HOUR)
        self.assertEqual(parse_time_arg("now+5m", self.NOW), self.NOW + 5 * MINUTE)
        self.assertEqual(parse_time_arg("now - 30s", self.NOW), self.NOW - 30 * SECOND)

    def test_absolute(self) -> None:
        self.assertEqual(parse_time_arg("1600000000", self.NOW), 1_600_000_000_000)
        self.assertEqual(parse_time_arg("2024-03-01T12:00:00Z", self.NOW), MARCH_1)

    def test_bad_relative(self) -> None:
        with self.assertRaises(ParseError):
            parse_time_arg("now-soon", self.NOW)


class FormatTimestampTests(unittest.TestCase):
    def test_utc_iso(self) -> None:
        self.assertEqual(format_timestamp(MARCH_1), "2024-03-01T12:00:00Z")
        self.assertEqual(format_timestamp(MARCH_1 + 250), "2024-03-01T12:00:00.250Z")
        self.assertEqual(format_timestamp(0), "1970-01-01T00:00:00Z")

    def test_round_trip(self) -> None:
        for ms in (MARCH_1, MARCH_1 + 7, -1500):
            with self.subTest(ms=ms):
                self.assertEqual(parse_timestamp(format_timestamp(ms)), ms)

    def test_ms_to_datetime_is_aware(self) -> None:
        dt = ms_to_datetime(MARCH_1)
        self.assertEqual(dt.utcoffset().total_seconds(), 0)
        self.assertEqual((dt.year, dt.month, dt.day, dt.hour), (2024, 3, 1, 12))


if __name__ == "__main__":
    unittest.main()
