import unittest

from paystream import taxreport


class FakeLedger:
    def __init__(self, balances):
        self.balances = balances
        self.asked = []

    def accounts(self):
        return sorted(self.balances)

    def balance(self, account, until=None):
        self.asked.append((account, until))
        return self.balances[account]


class TaxReportTest(unittest.TestCase):
    def test_lines_per_region(self):
        ledger = FakeLedger({"tax_payable:US-CA": 21.75, "tax_payable:GB": 40.0, "revenue:subscriptions": 300.0})
        lines = taxreport.tax_lines(ledger)
        self.assertEqual([(l.region, l.rate, l.collected) for l in lines], [("GB", 20.0, 40.0), ("US-CA", 7.25, 21.75)])
        self.assertEqual(taxreport.total_due(lines), 61.75)

    def test_nothing_to_remit_is_left_out(self):
        ledger = FakeLedger({"tax_payable:US-CA": 0, "tax_payable:GB": -3.0})
        self.assertEqual(taxreport.tax_lines(ledger), [])

    def test_until_is_passed_on(self):
        ledger = FakeLedger({"tax_payable:GB": 1.0})
        taxreport.tax_lines(ledger, until="2024-03-31")
        self.assertEqual(ledger.asked, [("tax_payable:GB", "2024-03-31")])


if __name__ == "__main__":
    unittest.main()
