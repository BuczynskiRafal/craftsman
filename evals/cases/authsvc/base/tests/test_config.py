import unittest
from datetime import timedelta

from authsvc.config import Settings
from authsvc.errors import ValidationError


class SettingsTest(unittest.TestCase):
    def test_defaults(self):
        s = Settings()
        self.assertEqual(s.session_ttl, timedelta(days=7))
        self.assertGreaterEqual(s.hash_iterations, 100_000)

    def test_from_mapping(self):
        s = Settings.from_mapping({"AUTHSVC_SESSION_TTL": "12h", "AUTHSVC_LOGIN_ATTEMPTS": "3", "OTHER": "x"})
        self.assertEqual(s.session_ttl, timedelta(hours=12))
        self.assertEqual(s.login_attempts, 3)

    def test_bad_integer(self):
        with self.assertRaises(ValidationError):
            Settings.from_mapping({"AUTHSVC_LOGIN_ATTEMPTS": "many"})

    def test_with_overrides(self):
        self.assertEqual(Settings().with_overrides(max_sessions_per_user=2).max_sessions_per_user, 2)


if __name__ == "__main__":
    unittest.main()
