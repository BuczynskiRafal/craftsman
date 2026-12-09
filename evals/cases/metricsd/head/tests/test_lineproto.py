import unittest

from metricsd.errors import ParseError
from metricsd.lineproto import format_line, parse_line, parse_lines


class ParseLineTests(unittest.TestCase):
    def test_full_line(self) -> None:
        sample = parse_line('cpu{host="a",dc="eu"} 0.5 1700000000000')
        self.assertEqual(sample.name, "cpu")
        self.assertEqual(sample.labels, {"host": "a", "dc": "eu"})
        self.assertEqual(sample.value, 0.5)
        self.assertEqual(sample.ts, 1_700_000_000_000)

    def test_timestamp_in_seconds_or_iso(self) -> None:
        self.assertEqual(parse_line("cpu 1 1700000000").ts, 1_700_000_000_000)
        self.assertEqual(parse_line("cpu 1 1700000000.5").ts, 1_700_000_000_500)
        self.assertEqual(parse_line("cpu 1 2023-11-14T22:13:20Z").ts, 1_700_000_000_000)

    def test_without_labels_and_timestamp(self) -> None:
        sample = parse_line("requests_total 12")
        self.assertEqual((sample.name, sample.labels, sample.value, sample.ts), ("requests_total", {}, 12.0, None))

    def test_braces_inside_label_values(self) -> None:
        sample = parse_line('http{path="/a}b"} 1')
        self.assertEqual(sample.labels, {"path": "/a}b"})

    def test_comments_and_blank_lines(self) -> None:
        self.assertIsNone(parse_line("# TYPE cpu gauge"))
        self.assertIsNone(parse_line("   "))

    def test_errors(self) -> None:
        for line in ("1cpu 1", "cpu", "cpu x", "cpu 1 2 3", 'cpu{host="a" 1', "cpu inf", "cpu 1 nan", "cpu 1 noon"):
            with self.subTest(line=line), self.assertRaises(ParseError):
                parse_line(line)

    def test_parse_lines_numbers_lines(self) -> None:
        found = list(parse_lines(["# header", "a 1", "", "b 2 1700000000000"]))
        self.assertEqual([n for n, _ in found], [2, 4])

    def test_parse_lines_error_names_the_line(self) -> None:
        with self.assertRaisesRegex(ParseError, "line 2"):
            list(parse_lines(["a 1", "b"]))


class FormatLineTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        line = format_line("cpu", {"host": "a"}, 0.25, 1_700_000_000_500)
        self.assertEqual(line, 'cpu{host="a"} 0.25 1700000000500')
        sample = parse_line(line)
        self.assertEqual((sample.value, sample.ts), (0.25, 1_700_000_000_500))

    def test_without_timestamp(self) -> None:
        self.assertEqual(format_line("up", {}, 1.0), "up 1.0")


if __name__ == "__main__":
    unittest.main()
