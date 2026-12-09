import unittest

from paystream import mrr, subscriptions
from tests.helpers import D, fixture


class MrrTest(unittest.TestCase):
    def test_monthly_value(self):
        fx = fixture(self)
        self.assertEqual(mrr.monthly_value(fx.catalog.plan("pro"), 2), 58.0)
        self.assertEqual(mrr.monthly_value(fx.catalog.plan("team-annual"), 1), 82.5)
        self.assertEqual(mrr.monthly_value(fx.catalog.plan("pro-annual"), 1), 24.17)

    def test_mrr_counts_paying_subscriptions(self):
        fx = fixture(self)
        s = fx.store
        team, _ = subscriptions.subscribe(s, fx.catalog, fx.settings, fx.customer().id, "team", D(2024, 3, 1))
        subscriptions.set_addon(s, fx.catalog, fx.settings, team, "extra-seat", 2, D(2024, 3, 1))
        subscriptions.subscribe(s, fx.catalog, fx.settings, fx.customer().id, "pro-annual", D(2024, 3, 1))
        subscriptions.subscribe(s, fx.catalog, fx.settings, fx.customer().id, "pro", D(2024, 3, 1))  # trial
        self.assertEqual(mrr.mrr(s, fx.catalog), 133.15)
        self.assertEqual(mrr.mrr_by_plan(s, fx.catalog), {"pro-annual": 24.17, "team": 108.98})


if __name__ == "__main__":
    unittest.main()
