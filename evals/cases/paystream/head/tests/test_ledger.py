import unittest

from paystream.errors import PeriodClosed, UnbalancedEntry, UnknownAccount, ValidationError
from paystream.ledger import Entry, Leg, Ledger, credit, debit
from tests.helpers import D


def sale(entry_id="je_1", on=D(2024, 3, 1), amount=1000, tax=73):
    return Entry(entry_id, on, "sale", [
        debit("accounts_receivable", amount + tax),
        credit("revenue:subscriptions", amount),
        credit("tax_payable:US-CA", tax),
    ])


class LedgerTest(unittest.TestCase):
    def test_legs_are_signed(self):
        self.assertEqual(debit("cash", 500), Leg("cash", 500))
        self.assertEqual(credit("cash", 500), Leg("cash", -500))
        self.assertEqual((Leg("cash", -500).debit, Leg("cash", -500).credit), (0, 500))
        self.assertEqual(sale().total_debits(), sale().total_credits())

    def test_balances_are_debits_minus_credits(self):
        ledger = Ledger()
        ledger.post(sale())
        ledger.post(Entry("je_2", D(2024, 3, 2), "pay", [debit("cash", 400), credit("accounts_receivable", 400)]))
        self.assertEqual(ledger.balance("accounts_receivable"), 673)
        self.assertEqual(ledger.balance("revenue:subscriptions"), -1000)
        self.assertEqual(ledger.balance("tax_payable:US-CA"), -73)
        self.assertEqual(ledger.balance("cash"), 400)
        self.assertTrue(ledger.is_balanced())

    def test_balance_until(self):
        ledger = Ledger([sale(on=D(2024, 3, 1)), sale("je_2", on=D(2024, 4, 1))])
        self.assertEqual(ledger.balance("revenue:subscriptions", D(2024, 3, 31)), -1000)
        self.assertEqual(ledger.balances("revenue"), {"revenue:subscriptions": -2000})

    def test_unbalanced(self):
        with self.assertRaises(UnbalancedEntry):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "bad", [debit("cash", 100), credit("revenue:x", 99)]))

    def test_unknown_account_and_bad_legs(self):
        with self.assertRaises(UnknownAccount):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "bad", [debit("petty", 100), credit("cash", 100)]))
        with self.assertRaises(UnknownAccount):
            Ledger().balance("petty")
        with self.assertRaises(ValidationError):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "zero", [debit("cash", 0), credit("cash", 0)]))
        with self.assertRaises(ValidationError):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "float", [Leg("cash", 1.5), Leg("revenue:x", -1.5)]))
        with self.assertRaises(ValidationError):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "empty", []))

    def test_lock(self):
        ledger = Ledger()
        ledger.lock(D(2024, 3, 1))
        with self.assertRaises(PeriodClosed):
            ledger.post(sale(on=D(2024, 2, 29)))
        ledger.post(sale(on=D(2024, 3, 1)))
        with self.assertRaises(ValidationError):
            ledger.lock(D(2024, 2, 1))

    def test_round_trip(self):
        ledger = Ledger([sale()], D(2024, 1, 1))
        again = Ledger.from_dict(ledger.to_dict())
        self.assertEqual(again.entries, ledger.entries)
        self.assertEqual(again.locked_before, D(2024, 1, 1))
        self.assertEqual(again.entries_for(""), again.entries)


if __name__ == "__main__":
    unittest.main()
