import unittest

from metricsd.errors import ParseError
from metricsd.labels import Matcher, canonical, format_labels, matches_all, parse_labels, parse_matchers


class LabelSetTests(unittest.TestCase):
    def test_canonical_sorts_by_name(self) -> None:
        self.assertEqual(canonical({"b": "2", "a": "1"}), (("a", "1"), ("b", "2")))

    def test_format(self) -> None:
        self.assertEqual(format_labels({"b": "2", "a": "1"}), '{a="1",b="2"}')
        self.assertEqual(format_labels({}), "")
        self.assertEqual(format_labels((("a", "x"),)), '{a="x"}')

    def test_format_escapes(self) -> None:
        self.assertEqual(format_labels({"a": 'say "hi"\n\\'}), '{a="say \\"hi\\"\\n\\\\"}')

    def test_parse(self) -> None:
        self.assertEqual(parse_labels('{a="1", b="two"}'), {"a": "1", "b": "two"})
        self.assertEqual(parse_labels("{}"), {})
        self.assertEqual(parse_labels(""), {})

    def test_parse_round_trips_escapes(self) -> None:
        labels = {"a": 'say "hi"\n\\', "b": "x,y}"}
        self.assertEqual(parse_labels(format_labels(labels)), labels)

    def test_parse_errors(self) -> None:
        for text in ('{a=1}', '{a="1"', 'a="1"', '{a="1" b="2"}', '{a="1",a="2"}', '{1a="x"}', '{a!="x"}'):
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_labels(text)


class MatcherTests(unittest.TestCase):
    def test_operators(self) -> None:
        labels = {"host": "web-1", "dc": "eu"}
        self.assertTrue(Matcher("host", "=", "web-1").matches(labels))
        self.assertTrue(Matcher("dc", "!=", "us").matches(labels))
        self.assertTrue(Matcher("host", "=~", "web-.*").matches(labels))
        self.assertFalse(Matcher("host", "=~", "web").matches(labels))
        self.assertTrue(Matcher("host", "!~", "db-.*").matches(labels))

    def test_missing_label_is_empty(self) -> None:
        self.assertTrue(Matcher("zone", "=", "").matches({}))
        self.assertFalse(Matcher("zone", "!=", "").matches({}))

    def test_parse_matchers(self) -> None:
        matchers = parse_matchers('{host=~"web.*", dc!="us"}')
        self.assertEqual(matchers, [Matcher("host", "=~", "web.*"), Matcher("dc", "!=", "us")])
        self.assertTrue(matches_all(matchers, {"host": "web-2", "dc": "eu"}))
        self.assertFalse(matches_all(matchers, {"host": "web-2", "dc": "us"}))

    def test_bad_regex(self) -> None:
        with self.assertRaises(ParseError):
            parse_matchers('{host=~"("}')

    def test_str(self) -> None:
        self.assertEqual(str(Matcher("a", "=~", "x.*")), 'a=~"x.*"')


if __name__ == "__main__":
    unittest.main()
