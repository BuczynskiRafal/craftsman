import unittest

from paystream import events
from tests.helpers import D, fixture


class EventsTest(unittest.TestCase):
    def test_record_and_history(self):
        fx = fixture(self)
        events.record(fx.store, D(2024, 3, 1), "invoice.finalized", invoice="inv_0001", total=31.1)
        events.record(fx.store, D(2024, 3, 2), "payment.received", payment="pay_0001", invoice="inv_0001")
        events.record(fx.store, D(2024, 3, 2), "invoice.voided", invoice="inv_0002")
        self.assertEqual([e["kind"] for e in events.history(fx.store, "inv_0001")],
                         ["invoice.finalized", "payment.received"])
        with self.assertRaises(ValueError):
            events.record(fx.store, D(2024, 3, 1), "invoice.exploded")


if __name__ == "__main__":
    unittest.main()
