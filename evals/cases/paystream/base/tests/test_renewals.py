import unittest

from paystream import renewals, subscriptions
from tests.helpers import D, fixture


class RenewalsTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store

    def _subscribe(self, plan, on, customer=None, **kw):
        customer = customer or self.fx.customer()
        sub, _ = subscriptions.subscribe(self.store, self.fx.catalog, self.fx.settings, customer.id, plan, on, **kw)
        return sub

    def _renew(self, on):
        return renewals.renew_due(self.store, self.fx.catalog, self.fx.settings, on)

    def test_nothing_due(self):
        self._subscribe("team", D(2024, 3, 1))
        self.assertEqual(self._renew(D(2024, 3, 31)), [])

    def test_monthly_renewal_keeps_anchor(self):
        sub = self._subscribe("team", D(2024, 1, 31))
        self.assertEqual(sub.period_end, D(2024, 2, 29))
        [invoice] = self._renew(D(2024, 2, 29))
        self.assertEqual((sub.period_start, sub.period_end), (D(2024, 2, 29), D(2024, 3, 31)))
        self.assertEqual(invoice.total, 99.0)
        self.assertEqual(invoice.issued_on, D(2024, 2, 29))

    def test_trial_converts(self):
        sub = self._subscribe("pro", D(2024, 3, 1))
        [invoice] = self._renew(D(2024, 3, 15))
        self.assertEqual(sub.status, "active")
        self.assertEqual((sub.period_start, sub.period_end), (D(2024, 3, 15), D(2024, 4, 15)))
        self.assertEqual(invoice.total, 29.0)

    def test_cancel_at_period_end(self):
        sub = self._subscribe("team", D(2024, 3, 1))
        subscriptions.cancel(self.store, sub, D(2024, 3, 10))
        self.assertEqual(self._renew(D(2024, 4, 1)), [])
        self.assertEqual((sub.status, sub.cancelled_on), ("cancelled", D(2024, 4, 1)))

    def test_repeating_coupon_runs_out(self):
        sub = self._subscribe("team", D(2024, 1, 1), coupon_code="LAUNCH25")
        discounts = [self._renew(day)[0].discount for day in (D(2024, 2, 1), D(2024, 3, 1), D(2024, 4, 1))]
        self.assertEqual(discounts, [24.75, 24.75, 0.0])
        self.assertEqual(sub.coupon_uses, 3)

    def test_credit_is_applied(self):
        customer = self.fx.customer(balance=300.0)
        self._subscribe("team", D(2024, 3, 1), customer=customer)
        [invoice] = self._renew(D(2024, 4, 1))
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(customer.balance, 53.0)


if __name__ == "__main__":
    unittest.main()
