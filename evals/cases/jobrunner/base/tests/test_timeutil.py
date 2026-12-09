import unittest

from jobrunner.clock import FakeClock
from jobrunner.timeutil import format_duration, format_ts, new_run_id, parse_ts


class TimeutilTests(unittest.TestCase):
    def test_format_and_parse(self) -> None:
        self.assertEqual(format_ts(0), "1970-01-01T00:00:00Z")
        self.assertEqual(format_ts(None), "-")
        self.assertEqual(parse_ts("2023-11-14T22:13:20Z"), 1_700_000_000.0)
        with self.assertRaises(ValueError):
            parse_ts("yesterday")

    def test_durations(self) -> None:
        cases = {0.04: "0.0s", 1.25: "1.2s", 59.9: "59.9s", 185: "3m05s", 7260: "2h01m", -3: "0.0s"}
        for seconds, text in cases.items():
            with self.subTest(seconds=seconds):
                self.assertEqual(format_duration(seconds), text)

    def test_run_id(self) -> None:
        run_id = new_run_id(FakeClock(1_700_000_000.0))
        self.assertRegex(run_id, r"^20231114T221320-[0-9a-f]{4}$")
