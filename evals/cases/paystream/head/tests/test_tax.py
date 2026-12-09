import unittest

from paystream import tax
from paystream.errors import ValidationError


class TaxTest(unittest.TestCase):
    def test_rate_for_is_case_insensitive(self):
        self.assertEqual(tax.rate_for("us-ca"), 7.25)
        self.assertEqual(tax.rate_for("GB"), 20.0)

    def test_unknown_region(self):
        with self.assertRaises(ValidationError):
            tax.rate_for("XX")

    def test_tax_on(self):
        self.assertEqual(tax.tax_on(2900, 7.25), 210)
        self.assertEqual(tax.tax_on(10000, 8.875), 888)
        self.assertEqual(tax.tax_on(10000, 0.0), 0)
        self.assertEqual(tax.tax_on(1500, 7.25), 109)

    def test_tax_on_credit(self):
        self.assertEqual(tax.tax_on(-1500, 7.25), -109)

    def test_accounts(self):
        self.assertEqual(tax.tax_account("us-ca"), "tax_payable:US-CA")
        self.assertEqual(tax.region_of_account("tax_payable:GB"), "GB")
        self.assertIsNone(tax.region_of_account("revenue:addons"))


if __name__ == "__main__":
    unittest.main()
