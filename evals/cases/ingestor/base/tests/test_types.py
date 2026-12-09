import datetime as dt
import decimal
import unittest

from ingestor import types


class ConvertTest(unittest.TestCase):
    def test_int(self):
        self.assertEqual(types.convert("int", " 42 "), 42)
        self.assertEqual(types.convert("int", 3.0), 3)
        self.assertEqual(types.convert("int", "1_000"), 1000)
        with self.assertRaises(ValueError):
            types.convert("int", "4.5")
        with self.assertRaises(ValueError):
            types.convert("int", True)

    def test_float_and_decimal(self):
        self.assertEqual(types.convert("float", "2.5"), 2.5)
        self.assertEqual(types.convert("decimal", "2.50"), decimal.Decimal("2.50"))
        self.assertEqual(types.convert("decimal", 0.1), decimal.Decimal("0.1"))
        with self.assertRaises(ValueError):
            types.convert("decimal", "NaN")

    def test_bool(self):
        self.assertIs(types.convert("bool", "Yes"), True)
        self.assertIs(types.convert("bool", "0"), False)
        with self.assertRaises(ValueError):
            types.convert("bool", "maybe")

    def test_dates(self):
        self.assertEqual(types.convert("date", "2024-02-29"), dt.date(2024, 2, 29))
        value = types.convert("datetime", "2024-02-29T10:00:00Z")
        self.assertEqual(value.utcoffset(), dt.timedelta(0))
        with self.assertRaises(ValueError):
            types.convert("date", "29.02.2024")

    def test_empty_string_is_missing_except_for_str(self):
        self.assertIsNone(types.convert("int", ""))
        self.assertIsNone(types.convert("date", "  "))
        self.assertEqual(types.convert("str", ""), "")
        self.assertIsNone(types.convert("str", None))

    def test_unknown_type(self):
        with self.assertRaises(KeyError):
            types.convert("uuid", "x")

    def test_to_json_value(self):
        self.assertEqual(types.to_json_value(dt.date(2024, 1, 2)), "2024-01-02")
        self.assertEqual(types.to_json_value(decimal.Decimal("1.50")), "1.50")
        self.assertEqual(types.to_json_value(3), 3)


if __name__ == "__main__":
    unittest.main()
