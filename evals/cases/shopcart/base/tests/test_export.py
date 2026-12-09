import csv
import io
import unittest

from shopcart.export import COLUMNS, orders_csv
from tests.test_order import make_order


class ExportTest(unittest.TestCase):
    def test_csv(self):
        text = orders_csv([make_order(), make_order(order_id="ord-000002", coupon_code="SPRING10", coupon_cents=130)])
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(list(rows[0].keys()), list(COLUMNS))
        self.assertEqual(rows[0]["total"], "19.93")
        self.assertEqual(rows[0]["coupon_code"], "")
        self.assertEqual(rows[1]["coupon"], "1.30")
        self.assertEqual(rows[1]["user_id"], "alice")

    def test_empty(self):
        self.assertEqual(orders_csv([]).splitlines(), [",".join(COLUMNS)])


if __name__ == "__main__":
    unittest.main()
