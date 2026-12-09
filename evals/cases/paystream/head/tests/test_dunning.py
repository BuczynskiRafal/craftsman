import datetime as dt
import unittest

from paystream import dunning, invoices
from paystream.models import InvoiceLine, Subscription
from tests.helpers import D, fixture


class DunningTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store

    def _open(self, card="card_ok", amount=2900):
        customer = self.fx.customer(card=card)
        sub = self.store.add_subscription(
            Subscription(self.store.ids.next("subscription"), customer.id, "pro", "active", D(2024, 3, 1), D(2024, 4, 1))
        )
        invoice = invoices.new_invoice(self.store, customer.id, sub.id, [InvoiceLine("Pro", amount)])
        invoices.compute_totals(invoice)
        invoices.finalize(self.store, invoice, D(2024, 3, 1), 14)
        return invoice, sub

    def test_not_before_due(self):
        self._open()
        self.assertEqual(dunning.run(self.store, self.fx.gateway, D(2024, 3, 15), self.fx.settings), [])

    def test_charges_past_due(self):
        invoice, sub = self._open()
        actions = dunning.run(self.store, self.fx.gateway, D(2024, 3, 16), self.fx.settings)
        self.assertEqual([a.action for a in actions], ["charged"])
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(sub.status, "active")

    def test_retry_schedule_then_write_off(self):
        invoice, sub = self._open(card="decline_card")
        settings = self.fx.settings
        day = D(2024, 3, 16)
        expected = [D(2024, 3, 17), D(2024, 3, 20), D(2024, 3, 27)]
        for want in expected:
            actions = dunning.run(self.store, self.fx.gateway, day, settings)
            self.assertEqual(actions[0].action, "retry_scheduled")
            self.assertEqual(invoice.next_attempt_on, want)
            self.assertEqual(sub.status, "past_due")
            self.assertEqual(dunning.run(self.store, self.fx.gateway, want - dt.timedelta(days=1), settings), [])
            day = want
        actions = dunning.run(self.store, self.fx.gateway, day, settings)
        self.assertEqual(actions[0].action, "written_off")
        self.assertEqual(invoice.status, "uncollectible")
        self.assertEqual(sub.status, "suspended")
        self.assertEqual(self.store.ledger.balance("bad_debt"), 2900)
        self.assertEqual(self.store.ledger.balance("accounts_receivable"), 0)

    def test_waits_for_next_attempt(self):
        invoice, _ = self._open(card="decline_card")
        dunning.run(self.store, self.fx.gateway, D(2024, 3, 16), self.fx.settings)
        self.assertEqual(dunning.run(self.store, self.fx.gateway, D(2024, 3, 16), self.fx.settings), [])
        self.assertEqual(invoice.attempts, 1)

    def test_small_balances_are_skipped(self):
        invoice, _ = self._open(amount=75)
        actions = dunning.run(self.store, self.fx.gateway, D(2024, 3, 16), self.fx.settings)
        self.assertEqual([(a.action, a.detail) for a in actions], [("skipped", "below the dunning minimum")])
        self.assertEqual(invoice.status, "open")

    def test_minimum_comes_from_settings(self):
        invoice, _ = self._open(amount=2900)
        self.fx.settings.min_dunning_cents = 5000
        actions = dunning.run(self.store, self.fx.gateway, D(2024, 3, 16), self.fx.settings)
        self.assertEqual([a.action for a in actions], ["skipped"])
        self.assertEqual(invoice.attempts, 0)

    def test_no_card_is_skipped(self):
        self._open(card="")
        actions = dunning.run(self.store, self.fx.gateway, D(2024, 3, 16), self.fx.settings)
        self.assertEqual(actions[0].action, "skipped")


if __name__ == "__main__":
    unittest.main()
