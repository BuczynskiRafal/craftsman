import io
import unittest

from authsvc import importer
from tests.helpers import add_user, make_service

CSV = """legacy_id,username,expires,ip,user_agent
p-1,alice,2026-03-20 18:00:00,10.0.0.1,Firefox
p-2,alice,2026-02-01 00:00:00,10.0.0.2,Firefox
p-3,ghost,2026-03-20 18:00:00,10.0.0.3,Safari
p-4,alice,tomorrow,10.0.0.4,Safari
"""


class ImporterTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.alice = add_user(self.svc, "alice")

    def test_import_csv(self):
        result = importer.import_csv(self.svc, io.StringIO(CSV))
        self.assertEqual(list(result.tokens), ["p-1"])
        self.assertEqual(result.expired, ["p-2"])
        self.assertEqual(result.unknown_users, ["p-3"])
        self.assertEqual(len(result.errors), 1)
        session = self.svc.sessions.authenticate(result.tokens["p-1"])
        self.assertEqual((session.user_id, session.ip, session.user_agent), (self.alice.id, "10.0.0.1", "Firefox"))

    def test_missing_columns(self):
        result = importer.import_csv(self.svc, io.StringIO("legacy_id,username\nx,alice\n"))
        self.assertEqual(result.tokens, {})
        self.assertIn("missing columns", result.errors[0])

    def test_disabled_user_is_skipped(self):
        self.svc.users.set_disabled(self.alice.id, True)
        result = importer.import_csv(self.svc, io.StringIO(CSV))
        self.assertEqual(result.tokens, {})
        self.assertIn("p-1", result.unknown_users)


if __name__ == "__main__":
    unittest.main()
