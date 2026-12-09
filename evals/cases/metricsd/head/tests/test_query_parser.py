import unittest

from metricsd.errors import ParseError
from metricsd.labels import Matcher
from metricsd.query.parser import Call, Selector, parse_query


class ParserTests(unittest.TestCase):
    def test_bare_selector(self) -> None:
        self.assertEqual(parse_query("cpu"), Selector("cpu"))

    def test_selector_with_matchers_and_range(self) -> None:
        expr = parse_query('cpu{host="a", dc=~"eu.*"}[5m]')
        self.assertEqual(expr, Selector("cpu", (Matcher("host", "=", "a"), Matcher("dc", "=~", "eu.*")), 300_000))

    def test_call(self) -> None:
        self.assertEqual(parse_query("avg(cpu[1h])"), Call("avg", (), Selector("cpu", (), 3_600_000)))

    def test_call_with_argument(self) -> None:
        expr = parse_query("quantile(0.9, latency{path=\"/a\"}[10m])")
        self.assertEqual(expr.fn, "quantile")
        self.assertEqual(expr.args, (0.9,))
        self.assertEqual(expr.selector.range_ms, 600_000)

    def test_spaces(self) -> None:
        self.assertEqual(parse_query("  max( cpu [ 5m ] )  "), Call("max", (), Selector("cpu", (), 300_000)))

    def test_range_in_milliseconds(self) -> None:
        self.assertEqual(parse_query("max(cpu[250ms])").selector.range_ms, 250)
        self.assertEqual(parse_query("max(cpu[1h30m])").selector.range_ms, 5_400_000)

    def test_matcher_values_with_brackets(self) -> None:
        expr = parse_query('cpu{path="/a]b}"}')
        self.assertEqual(expr.matchers, (Matcher("path", "=", "/a]b}"),))

    def test_errors(self) -> None:
        for text in ("", "1cpu", "avg(cpu", "avg()", "cpu[5x]", "cpu[0s]", "cpu extra", 'cpu{host="a"', "avg(0.5 cpu)"):
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_query(text)


if __name__ == "__main__":
    unittest.main()
