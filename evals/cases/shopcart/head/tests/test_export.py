import csv
import io
import unittest

from shopcart.export import COLUMNS, orders_csv
from tests.test_order import make_order


class ExportTest(unittest.TestCase):
    def test_csv(self):
        discounted = make_order(
            order_id="ord-000003",
            discounts=[
                {"rule_id": "tea3for2", "code": "TEA3FOR2", "label": "Tea", "amount_cents": 650},
                {"rule_id": "spring", "code": "SPRING10", "label": "Spring", "amount_cents": 65},
            ],
            discount_cents=715,
        )
        text = orders_csv([make_order(), make_order(order_id="ord-000002", coupon_code="SPRING10", coupon_cents=130), discounted])
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(list(rows[0].keys()), list(COLUMNS))
        self.assertEqual(rows[0]["total"], "19.93")
        self.assertEqual(rows[0]["coupon_code"], "")
        self.assertEqual(rows[1]["coupon"], "1.30")
        self.assertEqual(rows[1]["account_id"], "alice")
        self.assertEqual(rows[1]["discount"], "0.00")
        self.assertEqual(rows[2]["discount"], "7.15")
        self.assertEqual(rows[2]["discount_rules"], "tea3for2;spring")
        self.assertEqual(rows[2]["coupon"], "0.00")

    def test_empty(self):
        self.assertEqual(orders_csv([]).splitlines(), [",".join(COLUMNS)])


if __name__ == "__main__":
    unittest.main()
