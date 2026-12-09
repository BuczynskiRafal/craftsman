import json
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from shopcart.errors import CouponError, ValidationError
from shopcart.promotions import Coupon, CouponBook
from tests.helpers import START


def make_coupons():
    return CouponBook(
        [
            Coupon("SPRING10", percent=Decimal("10")),
            Coupon("FIVEOFF", amount_cents=500, min_subtotal_cents=2000),
            Coupon("OLDCODE", percent=Decimal("20"), expires_at=datetime(2026, 1, 1, tzinfo=timezone.utc)),
        ]
    )


class CouponTest(unittest.TestCase):
    def test_percent_and_amount(self):
        self.assertEqual(Coupon("TEN", percent=Decimal("10")).discount_for(1999), 200)
        self.assertEqual(Coupon("FIVE", amount_cents=500).discount_for(1999), 500)
        self.assertEqual(Coupon("FIVE", amount_cents=500).discount_for(300), 300)

    def test_needs_exactly_one_kind(self):
        with self.assertRaises(ValidationError):
            Coupon("BOTH", percent=Decimal("1"), amount_cents=1)
        with self.assertRaises(ValidationError):
            Coupon("NONE")

    def test_check(self):
        book = make_coupons()
        self.assertEqual(book.check("spring10", 100, START).code, "SPRING10")
        with self.assertRaises(CouponError):
            book.check("FIVEOFF", 1999, START)
        self.assertEqual(book.check("FIVEOFF", 2000, START).code, "FIVEOFF")
        with self.assertRaises(CouponError):
            book.check("OLDCODE", 5000, START)
        with self.assertRaises(CouponError):
            book.check("NOSUCH", 5000, START)

    def test_inactive_is_unknown(self):
        book = CouponBook([Coupon("GONE", percent=Decimal("5"), active=False)])
        with self.assertRaises(CouponError):
            book.get("GONE")

    def test_to_rule(self):
        rule = Coupon("FIVEOFF", amount_cents=500, min_subtotal_cents=2000, expires_at=START).to_rule()
        self.assertEqual((rule.rule_id, rule.kind, rule.code), ("coupon-fiveoff", "fixed", "FIVEOFF"))
        self.assertEqual((rule.amount_cents, rule.min_subtotal_cents, rule.ends_at), (500, 2000, START))
        self.assertIsNone(rule.per_account_limit)
        self.assertEqual([r.code for r in make_coupons().to_rules()], ["FIVEOFF", "OLDCODE", "SPRING10"])

    def test_load(self):
        rows = [
            {"code": "spring10", "percent": "10"},
            {"code": "FIVEOFF", "amount": "5.00", "min_subtotal": "20", "expires_at": "2026-06-01T00:00:00Z"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "coupons.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            book = CouponBook.load(path)
            self.assertEqual(CouponBook.load(Path(tmp) / "missing.json").all(), [])
        five = book.get("FIVEOFF")
        self.assertEqual(five.amount_cents, 500)
        self.assertEqual(five.min_subtotal_cents, 2000)
        self.assertEqual(five.expires_at, datetime(2026, 6, 1, tzinfo=timezone.utc))
        self.assertEqual([c.code for c in book.all()], ["FIVEOFF", "SPRING10"])


if __name__ == "__main__":
    unittest.main()
