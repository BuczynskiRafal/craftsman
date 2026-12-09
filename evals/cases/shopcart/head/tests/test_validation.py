import unittest

from shopcart.errors import ValidationError
from shopcart.validation import (
    parse_quantity_text,
    require_code,
    require_quantity,
    require_region,
    require_sku,
    require_account_id,
)


class ValidationTest(unittest.TestCase):
    def test_sku_is_upper_cased(self):
        self.assertEqual(require_sku(" mug-red "), "MUG-RED")
        with self.assertRaises(ValidationError):
            require_sku("a")
        with self.assertRaises(ValidationError):
            require_sku("MUG RED")

    def test_quantity(self):
        self.assertEqual(require_quantity(3), 3)
        self.assertEqual(require_quantity(0, allow_zero=True), 0)
        for bad in (0, -1, 100, 1.5, True, "2"):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                require_quantity(bad)

    def test_account_id(self):
        self.assertEqual(require_account_id("Alice"), "alice")
        with self.assertRaises(ValidationError):
            require_account_id("")
        with self.assertRaises(ValidationError):
            require_account_id("a b")

    def test_code_and_region(self):
        self.assertEqual(require_code(" spring10"), "SPRING10")
        with self.assertRaises(ValidationError):
            require_code("x")
        self.assertEqual(require_region("us-ca"), "US-CA")
        self.assertEqual(require_region("de"), "DE")
        with self.assertRaises(ValidationError):
            require_region("California")

    def test_quantity_text(self):
        self.assertEqual(parse_quantity_text(" 4 "), 4)
        self.assertEqual(parse_quantity_text("0", allow_zero=True), 0)
        with self.assertRaises(ValidationError):
            parse_quantity_text("four")
        with self.assertRaises(ValidationError):
            parse_quantity_text("0")


if __name__ == "__main__":
    unittest.main()
