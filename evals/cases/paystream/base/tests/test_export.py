import csv
import io
import json
import unittest

from paystream import export
from paystream.models import Invoice
from tests.helpers import D


def invoice(number, status="open", total=31.1, paid=0.0):
    return Invoice(
        id="inv_" + number[-4:],
        customer_id="cus_0001",
        subscription_id=None,
        status=status,
        number=number,
        subtotal=29.0,
        discount=0.0,
        tax=2.1,
        total=total,
        paid=paid,
        issued_on=D(2024, 3, 1),
        due_on=D(2024, 3, 15),
    )


class ExportTest(unittest.TestCase):
    def test_csv(self):
        rows = list(csv.DictReader(io.StringIO(export.to_csv([invoice("2024-000002", paid=10.0), invoice("2024-000001")]))))
        self.assertEqual([r["number"] for r in rows], ["2024-000001", "2024-000002"])
        self.assertEqual(rows[1]["total"], "31.10")
        self.assertEqual(rows[1]["amount_due"], "21.10")
        self.assertEqual(rows[0]["currency"], "USD")

    def test_drafts_are_left_out(self):
        self.assertEqual(export.to_csv([invoice("", status="draft")]).count("\n"), 1)

    def test_json(self):
        data = json.loads(export.to_json([invoice("2024-000001")]))
        self.assertEqual(data[0]["total"], 31.1)
        self.assertEqual(data[0]["due_on"], "2024-03-15")


if __name__ == "__main__":
    unittest.main()
