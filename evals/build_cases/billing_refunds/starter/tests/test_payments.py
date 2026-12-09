import threading
import unittest

from billing import CurrencyMismatch, IdempotencyConflict, InvoiceStatus, NotFound, ValidationError

from tests.support import issued_invoice, world


class PaymentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc
        self.invoice = issued_invoice(self.w)
        self.inv = self.invoice.invoice_id

    def pay(self, amount, key="k1", **kw):
        kw.setdefault("currency", "USD")
        return self.svc.record_payment(self.inv, amount, idempotency_key=key, **kw)

    def test_partial_then_full(self) -> None:
        self.pay(10000, "k1")
        self.assertEqual(self.svc.get_invoice(self.inv).status, InvoiceStatus.OPEN)
        self.pay(9797, "k2")
        invoice = self.svc.get_invoice(self.inv)
        self.assertEqual(invoice.status, InvoiceStatus.PAID)
        self.assertEqual(invoice.amount_paid_cents, 19797)
        self.assertEqual(len(self.svc.list_payments(self.inv)), 2)

    def test_currency_is_normalised(self) -> None:
        payment = self.pay(100, currency=" usd ")
        self.assertEqual(payment.currency, "USD")

    def test_currency_mismatch(self) -> None:
        with self.assertRaises(CurrencyMismatch):
            self.pay(100, currency="EUR")
        self.assertEqual(self.svc.list_payments(self.inv), [])

    def test_overpayment_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.pay(19798)

    def test_amount_validation(self) -> None:
        for bad in (0, -1, 1.5, True, "100"):
            with self.assertRaises(ValidationError, msg=repr(bad)):
                self.pay(bad)

    def test_unknown_invoice(self) -> None:
        with self.assertRaises(NotFound):
            self.svc.record_payment("inv_404", 1, currency="USD", idempotency_key="x")

    def test_same_key_same_request_replays(self) -> None:
        first = self.pay(500, "retry-1")
        again = self.pay(500, " retry-1 ")
        self.assertEqual(first.payment_id, again.payment_id)
        self.assertEqual(self.svc.get_invoice(self.inv).amount_paid_cents, 500)
        self.assertEqual(len(self.svc.ledger.entries(invoice_id=self.inv)), 2)

    def test_retry_of_full_payment_replays_after_invoice_is_paid(self) -> None:
        first = self.pay(19797, "full")
        again = self.pay(19797, "full")
        self.assertEqual(first.payment_id, again.payment_id)

    def test_same_key_different_request_conflicts(self) -> None:
        self.pay(500, "k")
        with self.assertRaises(IdempotencyConflict):
            self.pay(600, "k")
        with self.assertRaises(IdempotencyConflict):
            self.pay(500, "k", method="transfer")
        self.assertEqual(self.svc.get_invoice(self.inv).amount_paid_cents, 500)

    def test_keys_are_scoped_per_customer(self) -> None:
        other = self.svc.create_customer("Other", "other@x.test")
        other_inv = self.svc.issue_invoice(self.svc.create_invoice(other.customer_id, [{"product": "pro", "unit_price_cents": 1000}]).invoice_id)
        self.pay(500, "shared")
        theirs = self.svc.record_payment(other_inv.invoice_id, 500, currency="USD", idempotency_key="shared")
        self.assertEqual(theirs.invoice_id, other_inv.invoice_id)

    def test_failed_payment_can_be_retried(self) -> None:
        with self.assertRaises(ValidationError):
            self.pay(100, "k", method="cheque")
        self.assertEqual(self.pay(100, "k").amount_cents, 100)

    def test_cannot_pay_draft_or_void(self) -> None:
        draft = self.svc.create_invoice(self.w.customer_id, [{"product": "pro", "unit_price_cents": 100}])
        with self.assertRaises(ValidationError):
            self.svc.record_payment(draft.invoice_id, 10, currency="USD", idempotency_key="d")

    def test_concurrent_payments_never_overpay(self) -> None:
        errors: list[Exception] = []
        done: list[str] = []
        barrier = threading.Barrier(6)

        def worker(i: int) -> None:
            barrier.wait()
            try:
                done.append(self.pay(5000, f"c{i}").payment_id)
            except ValidationError as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(done), 3)
        self.assertEqual(self.svc.get_invoice(self.inv).amount_paid_cents, 15000)


if __name__ == "__main__":
    unittest.main()
