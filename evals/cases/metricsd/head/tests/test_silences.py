import json
import unittest

from metricsd.alerts.silences import Silence, is_silenced, load_silences, read_silences
from metricsd.errors import ParseError, StoreError
from metricsd.timeutil import parse_timestamp
from tests.helpers import TempDirTestCase

UNTIL = "2024-03-01 18:00"


class SilenceTests(unittest.TestCase):
    def test_from_dict(self) -> None:
        silence = Silence.from_dict({"matchers": '{alertname="cpu_high"}', "until": UNTIL, "comment": "deploy"})
        self.assertEqual(silence.until, parse_timestamp(UNTIL))
        self.assertEqual(silence.comment, "deploy")

    def test_matches_until_expiry(self) -> None:
        silence = Silence.from_dict({"matchers": '{alertname="cpu_high",host=~"web.*"}', "until": UNTIL})
        until = parse_timestamp(UNTIL)
        labels = {"alertname": "cpu_high", "host": "web-1"}
        self.assertTrue(silence.matches(labels, until - 1))
        self.assertFalse(silence.matches(labels, until))
        self.assertFalse(silence.matches({"alertname": "cpu_high", "host": "db-1"}, until - 1))

    def test_invalid_entries(self) -> None:
        for data in ({"matchers": '{a="b"}'}, {"until": UNTIL}, {"matchers": "{a=b}", "until": UNTIL}, "text"):
            with self.subTest(data=data), self.assertRaises(ParseError):
                Silence.from_dict(data)


class LoadTests(TempDirTestCase):
    def test_bad_entries_are_skipped_with_a_warning(self) -> None:
        warnings = []
        silences = load_silences(
            [
                {"matchers": '{alertname="a"}', "until": UNTIL},
                {"matchers": '{alertname="b"}', "until": "whenever"},
                {"matchers": '{alertname="c"}', "until": UNTIL},
            ],
            warn=warnings.append,
        )
        self.assertEqual(len(silences), 2)
        self.assertEqual(len(warnings), 1)
        self.assertIn("#1", warnings[0])

    def test_not_a_list(self) -> None:
        with self.assertRaises(ParseError):
            load_silences({"until": UNTIL})

    def test_read_file(self) -> None:
        self.assertEqual(read_silences(self.path("none.json")), [])
        path = self.write("s.json", json.dumps([{"matchers": '{alertname="a"}', "until": UNTIL}]))
        self.assertEqual(len(read_silences(path)), 1)
        self.write("bad.json", "[{")
        with self.assertRaises(StoreError):
            read_silences(self.path("bad.json"))

    def test_is_silenced(self) -> None:
        silences = load_silences([{"matchers": '{alertname="a"}', "until": UNTIL}])
        now = parse_timestamp(UNTIL) - 60
        self.assertTrue(is_silenced(silences, {"alertname": "a"}, now))
        self.assertFalse(is_silenced(silences, {"alertname": "b"}, now))


if __name__ == "__main__":
    unittest.main()
