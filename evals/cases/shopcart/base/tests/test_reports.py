import unittest

from shopcart import reports
from shopcart.events import Event


def placed(seq, order_id, user, total, at="2026-03-02T10:00:00Z", items=None, cart_id=None):
    data = {"order_id": order_id, "total_cents": total, "items": items or {}, "cart_id": cart_id}
    if user is not None:
        data["customer"] = user
    return Event(seq, "order.placed", at, data)


class ReportsTest(unittest.TestCase):
    def setUp(self):
        self.events = [
            placed(1, "ord-1", "alice", 1000, items={"TEA-01": 2}),
            placed(2, "ord-2", "bob", 5000, at="2026-03-03T08:00:00Z", items={"TEA-01": 1, "POT-01": 1}),
            placed(3, "ord-3", "alice", 700, items={"MUG-RED": 3}),
            Event(4, "order.cancelled", "2026-03-03T09:00:00Z", {"order_id": "ord-3", "customer": "alice"}),
            placed(5, "ord-4", None, 300),
        ]

    def test_daily_revenue(self):
        self.assertEqual(reports.daily_revenue(self.events), {"2026-03-02": 1300, "2026-03-03": 5000})

    def test_sales_by_customer(self):
        sales = reports.sales_by_customer(self.events)
        self.assertEqual(sales["alice"], {"orders": 1, "revenue_cents": 1000})
        self.assertEqual(sales["bob"], {"orders": 1, "revenue_cents": 5000})
        self.assertEqual(sales[reports.UNKNOWN_CUSTOMER]["orders"], 1)

    def test_top_customers_skips_unknown(self):
        self.assertEqual(reports.top_customers(self.events), [("bob", 5000), ("alice", 1000)])

    def test_top_products(self):
        self.assertEqual(reports.top_products(self.events), [("TEA-01", 3), ("POT-01", 1)])

    def test_funnel(self):
        events = [
            Event(1, "cart.created", "t", {"cart_id": "c1"}),
            Event(2, "cart.created", "t", {"cart_id": "c2"}),
            Event(3, "cart.item_added", "t", {"cart_id": "c1"}),
            placed(4, "ord-1", "alice", 1, cart_id="c1"),
            Event(5, "cart.abandoned", "t", {"cart_id": "c2"}),
        ]
        self.assertEqual(reports.cart_funnel(events), {"created": 2, "with_items": 1, "ordered": 1, "abandoned": 1})


if __name__ == "__main__":
    unittest.main()
