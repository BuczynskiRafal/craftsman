import unittest

from authsvc import validation
from authsvc.errors import ValidationError


class ValidationTest(unittest.TestCase):
    def test_username(self):
        self.assertEqual(validation.normalize_username("  Alice.B "), "alice.b")
        for bad in ("a", "-alice", "al ice", "x" * 40):
            with self.assertRaises(ValidationError, msg=bad):
                validation.normalize_username(bad)

    def test_email_lowercases_domain_only(self):
        self.assertEqual(validation.normalize_email("Bob.Smith@Example.COM"), "Bob.Smith@example.com")
        with self.assertRaises(ValidationError):
            validation.normalize_email("bob@")

    def test_password(self):
        validation.validate_password("long enough pw", 10)
        with self.assertRaises(ValidationError):
            validation.validate_password("short", 10)
        with self.assertRaises(ValidationError):
            validation.validate_password(" padded password ", 10)
        with self.assertRaises(ValidationError):
            validation.validate_password("alice-is-great", 10, username="alice")

    def test_client_id_and_label(self):
        self.assertEqual(validation.normalize_client_id("Mobile-App"), "mobile-app")
        with self.assertRaises(ValidationError):
            validation.normalize_client_id("mobile app")
        self.assertEqual(validation.clean_label("  deploy   bot "), "deploy bot")
        with self.assertRaises(ValidationError):
            validation.clean_label("   ")


if __name__ == "__main__":
    unittest.main()
