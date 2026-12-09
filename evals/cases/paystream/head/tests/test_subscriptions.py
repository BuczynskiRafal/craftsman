import unittest

from paystream import subscriptions
from paystream.errors import StateError, ValidationError
from tests.helpers import D, fixture


class SubscribeTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store

    def _subscribe(self, customer, plan, on=D(2024, 3, 1), **kw):
        return subscriptions.subscribe(self.store, self.fx.catalog, self.fx.settings, customer.id, plan, on, **kw)

    def test_trial_has_no_invoice(self):
        sub, invoice = self._subscribe(self.fx.customer(), "pro")
        self.assertIsNone(invoice)
        self.assertEqual((sub.status, sub.period_end), ("trialing", D(2024, 3, 15)))

    def test_paid_plan_with_setup_fee(self):
        sub, invoice = self._subscribe(self.fx.customer(region="US-CA"), "team", quantity=2)
        self.assertEqual(sub.status, "active")
        self.assertEqual(sub.period_end, D(2024, 4, 1))
        self.assertEqual([line.kind for line in invoice.lines], ["plan", "setup"])
        self.assertEqual(invoice.subtotal, 24700)
        self.assertEqual(invoice.tax, 1791)
        self.assertEqual(invoice.total, 26491)
        self.assertEqual(invoice.status, "open")

    def test_coupon_is_redeemed(self):
        sub, invoice = self._subscribe(self.fx.customer(), "pro-annual", coupon_code="welcome10")
        self.assertEqual(invoice.discount, 2900)
        self.assertEqual(sub.coupon_uses, 1)
        self.assertEqual(self.store.redemptions, {"WELCOME10": 1})

    def test_addon_is_not_subscribable(self):
        with self.assertRaises(ValidationError):
            self._subscribe(self.fx.customer(), "extra-seat")

    def test_account_credit_is_used(self):
        customer = self.fx.customer(balance=10000)
        _, invoice = self._subscribe(customer, "team")
        self.assertEqual(invoice.paid, 10000)
        self.assertEqual(customer.balance, 0)


class ChangeTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store
        self.customer = self.fx.customer()
        self.sub, _ = subscriptions.subscribe(
            self.store, self.fx.catalog, self.fx.settings, self.customer.id, "team", D(2024, 4, 1)
        )

    def _change(self, plan, on, quantity=None):
        return subscriptions.change_plan(self.store, self.fx.catalog, self.fx.settings, self.sub, plan, on, quantity)

    def test_upgrade_quantity_is_invoiced(self):
        invoice = self._change("team", D(2024, 4, 11), quantity=3)
        self.assertEqual([line.kind for line in invoice.lines], ["proration", "proration"])
        self.assertEqual(invoice.total, 13860)
        self.assertEqual(self.sub.quantity, 3)

    def test_downgrade_becomes_credit(self):
        invoice = self._change("pro", D(2024, 4, 11))
        self.assertIsNone(invoice)
        self.assertEqual(self.customer.balance, 4900)
        self.assertEqual(self.store.ledger.balance("customer_credit"), -4900)
        self.assertEqual(self.sub.plan_code, "pro")

    def test_interval_change_rejected(self):
        with self.assertRaises(ValidationError):
            self._change("team-annual", D(2024, 4, 16))
        with self.assertRaises(ValidationError):
            self._change("team", D(2024, 4, 16))

    def test_addons(self):
        invoice = subscriptions.set_addon(self.store, self.fx.catalog, self.fx.settings, self.sub, "extra-seat", 2, D(2024, 4, 11))
        self.assertEqual(invoice.total, 699)
        self.assertEqual(invoice.lines[0].kind, "addon")
        self.assertEqual(self.sub.addons, {"extra-seat": 2})
        subscriptions.set_addon(self.store, self.fx.catalog, self.fx.settings, self.sub, "extra-seat", 0, D(2024, 4, 16))
        self.assertEqual(self.sub.addons, {})
        self.assertEqual(self.customer.balance, 532)

    def test_cancel(self):
        subscriptions.cancel(self.store, self.sub, D(2024, 4, 10))
        self.assertTrue(self.sub.cancel_at_period_end)
        self.assertEqual(self.sub.status, "active")
        subscriptions.cancel(self.store, self.sub, D(2024, 4, 10), at_period_end=False)
        self.assertEqual(self.sub.status, "cancelled")
        with self.assertRaises(StateError):
            self._change("pro", D(2024, 4, 16))


if __name__ == "__main__":
    unittest.main()
