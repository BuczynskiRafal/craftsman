import unittest
from decimal import Decimal

from paystream.errors import GatewayError, PaymentDeclined
from paystream.gateway import GatewayClient, SandboxTransport


class ScriptedTransport:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.seen = []

    def post(self, path, payload):
        self.seen.append((path, payload))
        return self.answers.pop(0)


class GatewayTest(unittest.TestCase):
    def test_charge_payload(self):
        transport = ScriptedTransport({"status": "succeeded", "id": "ch_1", "amount": "31.10", "currency": "usd"})
        charge = GatewayClient(transport).charge("cus_x", 31.1, "USD", "inv_1-0")
        self.assertEqual(charge.amount, Decimal("31.10"))
        self.assertEqual(transport.seen, [("/v1/charges", {"customer": "cus_x", "amount": "31.10", "currency": "usd",
                                                           "idempotency_key": "inv_1-0"})])

    def test_amount_rounding_and_positive(self):
        transport = ScriptedTransport({"status": "succeeded", "id": "ch_1", "amount": "0.13"})
        GatewayClient(transport).charge("c", 0.125, "USD", "k")
        self.assertEqual(transport.seen[0][1]["amount"], "0.13")
        with self.assertRaises(GatewayError):
            GatewayClient(ScriptedTransport()).charge("c", 0, "USD", "k")

    def test_declined_and_unexpected(self):
        with self.assertRaises(PaymentDeclined):
            GatewayClient(ScriptedTransport({"status": "declined"})).charge("c", 1, "USD", "k")
        with self.assertRaises(GatewayError):
            GatewayClient(ScriptedTransport({"status": "weird"})).charge("c", 1, "USD", "k")

    def test_sandbox_refunds(self):
        client = GatewayClient(SandboxTransport())
        charge = client.charge("cus_ok", 20, "EUR", "k")
        self.assertEqual(client.refund(charge.id, 15), "re_00001")
        with self.assertRaises(GatewayError):
            client.refund(charge.id, 5.01)
        with self.assertRaises(GatewayError):
            client.refund("ch_missing", 1)


if __name__ == "__main__":
    unittest.main()
