import unittest

from paystream.errors import PeriodClosed, UnbalancedEntry, UnknownAccount, ValidationError
from paystream.ledger import Entry, Leg, Ledger
from tests.helpers import D


def sale(entry_id="je_1", on=D(2024, 3, 1), amount=10.0, tax=0.73):
    return Entry(entry_id, on, "sale", [
        Leg("accounts_receivable", debit=amount + tax),
        Leg("revenue:subscriptions", credit=amount),
        Leg("tax_payable:US-CA", credit=tax),
    ])


class LedgerTest(unittest.TestCase):
    def test_post_and_balances_in_normal_direction(self):
        ledger = Ledger()
        ledger.post(sale())
        ledger.post(Entry("je_2", D(2024, 3, 2), "pay", [Leg("cash", debit=4.0), Leg("accounts_receivable", credit=4.0)]))
        self.assertEqual(ledger.balance("accounts_receivable"), 6.73)
        self.assertEqual(ledger.balance("revenue:subscriptions"), 10.0)
        self.assertEqual(ledger.balance("tax_payable:US-CA"), 0.73)
        self.assertEqual(ledger.balance("cash"), 4.0)
        self.assertTrue(ledger.is_balanced())

    def test_balance_until(self):
        ledger = Ledger([sale(on=D(2024, 3, 1)), sale("je_2", on=D(2024, 4, 1))])
        self.assertEqual(ledger.balance("revenue:subscriptions", D(2024, 3, 31)), 10.0)
        self.assertEqual(ledger.balances("revenue"), {"revenue:subscriptions": 20.0})

    def test_unbalanced(self):
        with self.assertRaises(UnbalancedEntry):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "bad", [Leg("cash", debit=1.0), Leg("revenue:x", credit=0.99)]))

    def test_unknown_account_and_bad_legs(self):
        with self.assertRaises(UnknownAccount):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "bad", [Leg("petty", debit=1.0), Leg("cash", credit=1.0)]))
        with self.assertRaises(ValidationError):
            Ledger().post(Entry("je_1", D(2024, 3, 1), "bad", [Leg("cash", debit=-1.0), Leg("cash", credit=-1.0)]))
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
