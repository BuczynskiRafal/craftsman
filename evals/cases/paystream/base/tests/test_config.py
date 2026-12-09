import json
import tempfile
import unittest
from pathlib import Path

from paystream import config
from paystream.errors import ValidationError


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        settings = config.load(None)
        self.assertEqual(settings.dunning_retry_days, (1, 3, 7))
        self.assertEqual(settings.min_dunning_amount, 1.0)

    def test_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({
                "currency": "eur", "invoice_due_days": 30, "dunning_retry_days": [2, 5],
                "min_dunning_amount": "2.50", "catalog": "plans.json", "team": "billing",
            }), encoding="utf-8")
            settings = config.load(path)
        self.assertEqual(settings.currency, "EUR")
        self.assertEqual(settings.invoice_due_days, 30)
        self.assertEqual(settings.dunning_retry_days, (2, 5))
        self.assertEqual(settings.min_dunning_amount, 2.5)
        self.assertEqual(settings.catalog_path, Path(tmp) / "plans.json")
        self.assertEqual(settings.extra, {"team": "billing"})

    def test_rejects(self):
        for data in ({"invoice_due_days": 0}, {"dunning_retry_days": [3, 1]}, {"min_dunning_amount": "x"},
                     {"gateway": "paypal"}):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                config.from_dict(data)


if __name__ == "__main__":
    unittest.main()
