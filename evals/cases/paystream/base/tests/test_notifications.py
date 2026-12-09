import unittest

from paystream import notifications
from paystream.models import Customer, Invoice, InvoiceLine, Payment
from tests.helpers import D


class NotificationsTest(unittest.TestCase):
    def setUp(self):
        self.customer = Customer("cus_1", "Ada", "ada@example.com", "GB", currency="GBP")
        self.invoice = Invoice(
            "inv_1", "cus_1", None, status="open", number="2024-000001", currency="GBP",
            lines=[InvoiceLine("Pro", 29.0), InvoiceLine("Seat", 4.99, kind="addon")],
            subtotal=33.99, discount=8.5, tax=5.1, total=30.59, paid=10.0, tax_rate=20.0,
            coupon_code="LAUNCH25", due_on=D(2024, 3, 15),
        )

    def test_invoice_email(self):
        subject, body = notifications.invoice_email(self.customer, self.invoice)
        self.assertEqual(subject, "Invoice 2024-000001: £30.59 due 2024-03-15")
        self.assertIn("Discount (LAUNCH25): -£8.50", body)
        self.assertIn("Tax (20%): £5.10", body)
        self.assertIn("Amount due by 2024-03-15: £20.59", body)

    def test_receipt_and_dunning(self):
        payment = Payment("pay_1", "inv_1", "cus_1", 10.0, D(2024, 3, 2))
        _, body = notifications.receipt_email(self.customer, payment, self.invoice)
        self.assertIn("we received £10.00 on 2024-03-02", body)
        self.invoice.attempts = 2
        subject, body = notifications.dunning_email(self.customer, self.invoice)
        self.assertIn("£20.59 (attempt 2)", body)


if __name__ == "__main__":
    unittest.main()
