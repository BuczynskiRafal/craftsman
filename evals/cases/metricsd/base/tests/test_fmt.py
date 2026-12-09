import unittest

from metricsd.fmt import format_value, table


class FmtTests(unittest.TestCase):
    def test_table(self) -> None:
        text = table(["name", "n"], [["a", 1], ["long", 100]], numeric=(1,))
        self.assertEqual(text.splitlines(), ["name    n", "a       1", "long  100"])

    def test_format_value(self) -> None:
        self.assertEqual(format_value(0.123456789), "0.123457")
        self.assertEqual(format_value(1e9), "1e+09")
        self.assertEqual(format_value(2.0), "2")


if __name__ == "__main__":
    unittest.main()
