import unittest

from paystream import validation
from paystream.errors import ValidationError


class ValidationTest(unittest.TestCase):
    def test_email(self):
        self.assertEqual(validation.email(" Ada@Example.COM "), "ada@example.com")
        with self.assertRaises(ValidationError):
            validation.email("ada@localhost")

    def test_name_region_code_quantity(self):
        self.assertEqual(validation.name("  Ada   Lovelace "), "Ada Lovelace")
        self.assertEqual(validation.region("us-ca"), "US-CA")
        self.assertEqual(validation.plan_code("Pro-Annual"), "pro-annual")
        self.assertEqual(validation.quantity(3), 3)
        for bad in (lambda: validation.name(" "), lambda: validation.region("XX"),
                    lambda: validation.plan_code("pro annual"), lambda: validation.quantity(0)):
            with self.assertRaises(ValidationError):
                bad()


if __name__ == "__main__":
    unittest.main()
