import unittest

from paystream import mrr, subscriptions
from tests.helpers import D, fixture


class MrrTest(unittest.TestCase):
    def test_monthly_value(self):
        fx = fixture(self)
        self.assertEqual(mrr.monthly_value(fx.catalog.plan("pro"), 2), 5800)
        self.assertEqual(mrr.monthly_value(fx.catalog.plan("team-annual"), 1), 8250)
        self.assertEqual(mrr.monthly_value(fx.catalog.plan("pro-annual"), 1), 2417)
        self.assertEqual(mrr.monthly_value(fx.catalog.plan("pro-annual"), 2), 4833)

    def test_mrr_counts_paying_subscriptions(self):
        fx = fixture(self)
        s = fx.store
        team, _ = subscriptions.subscribe(s, fx.catalog, fx.settings, fx.customer().id, "team", D(2024, 3, 1))
        subscriptions.set_addon(s, fx.catalog, fx.settings, team, "extra-seat", 2, D(2024, 3, 1))
        subscriptions.subscribe(s, fx.catalog, fx.settings, fx.customer().id, "pro-annual", D(2024, 3, 1))
        subscriptions.subscribe(s, fx.catalog, fx.settings, fx.customer().id, "pro", D(2024, 3, 1))  # trial
        self.assertEqual(mrr.mrr(s, fx.catalog), 13315)
        self.assertEqual(mrr.mrr_by_plan(s, fx.catalog), {"pro-annual": 2417, "team": 10898})


if __name__ == "__main__":
    unittest.main()
