import unittest

from paystream import aging, invoices
from paystream.models import InvoiceLine
from tests.helpers import D, fixture


class AgingTest(unittest.TestCase):
    def test_buckets(self):
        self.assertEqual([aging.bucket_for(d) for d in (-3, 0, 1, 30, 31, 60, 61, 90, 91)],
                         ["current", "current", "1-30", "1-30", "31-60", "31-60", "61-90", "61-90", "90+"])

    def test_report(self):
        fx = fixture(self)
        a, b = fx.customer(), fx.customer(name="Bob")
        for customer, day, amount in ((a, D(2024, 1, 1), 10.0), (a, D(2024, 3, 1), 5.5), (b, D(2023, 10, 1), 7.25)):
            inv = invoices.new_invoice(fx.store, customer.id, None, [InvoiceLine("x", amount)])
            invoices.compute_totals(inv)
            invoices.finalize(fx.store, inv, day, 14)
        rows = aging.aging(fx.store, D(2024, 3, 20))
        self.assertEqual([r.customer_id for r in rows], [a.id, b.id])
        self.assertEqual(rows[0].buckets["61-90"], 10.0)
        self.assertEqual(rows[0].buckets["1-30"], 5.5)
        self.assertEqual(rows[0].total, 15.5)
        self.assertEqual(rows[1].buckets["90+"], 7.25)
        self.assertEqual(aging.totals(rows)["90+"], 7.25)


if __name__ == "__main__":
    unittest.main()
