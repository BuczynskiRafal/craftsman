from __future__ import annotations

import unittest

from stockroom.errors import ValidationError
from stockroom.money import extend, format_money, parse_money
from stockroom.sku import is_normalized, normalize_sku


class SkuTests(unittest.TestCase):
    def test_canonical_forms(self) -> None:
        cases = {
            "ab-12": "AB-12",
            " AB 12 ": "AB-12",
            "ab_12": "AB-12",
            "ab--12": "AB-12",
            "x.9/z": "X-9-Z",
            "-ab-": "AB",
            "Q7": "Q7",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_sku(raw), expected)

    def test_idempotent(self) -> None:
        for raw in ("ab 12", "X-9-Z", "q7"):
            once = normalize_sku(raw)
            self.assertEqual(normalize_sku(once), once)
            self.assertTrue(is_normalized(once))

    def test_rejects(self) -> None:
        for raw in ("", "   ", "--", "AB#12", "Ä-1", "A" * 33):
            with self.subTest(raw=raw):
                with self.assertRaises(ValidationError):
                    normalize_sku(raw)
        with self.assertRaises(ValidationError):
            normalize_sku(12)  # type: ignore[arg-type]

    def test_is_normalized(self) -> None:
        self.assertFalse(is_normalized("ab-12"))
        self.assertFalse(is_normalized("AB#"))


class MoneyTests(unittest.TestCase):
    def test_parse(self) -> None:
        cases = {
            "12.50": 1250,
            "12,50": 1250,
            "$3": 300,
            "0.29": 29,
            "1.005": 101,
            "2.675": 268,
            "0.004": 0,
            "0": 0,
            " 7.1 ": 710,
        }
        for text, cents in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_money(text), cents)

    def test_parse_rejects(self) -> None:
        for text in ("", "abc", "-1", "1.2.3", "NaN", "inf"):
            with self.subTest(text=text):
                with self.assertRaises(ValidationError):
                    parse_money(text)

    def test_format(self) -> None:
        self.assertEqual(format_money(1250), "12.50")
        self.assertEqual(format_money(5), "0.05")
        self.assertEqual(format_money(0), "0.00")
        self.assertEqual(format_money(-101), "-1.01")

    def test_round_trip(self) -> None:
        for cents in (0, 1, 29, 101, 99999):
            self.assertEqual(parse_money(format_money(cents)), cents)

    def test_extend(self) -> None:
        self.assertEqual(extend(29, 3), 87)


if __name__ == "__main__":
    unittest.main()
