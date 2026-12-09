import io
import json
import unittest

from authsvc import audit, export
from tests.helpers import add_user, make_service


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        add_user(self.svc, "alice")
        self.svc.audit.record(audit.LOGIN_FAILED, ip="1.2.3.4", reason="bad password")

    def test_audit_csv(self):
        out = io.StringIO()
        count = export.write_audit_csv(self.svc.audit.query(), out)
        lines = out.getvalue().splitlines()
        self.assertEqual(count, 2)
        self.assertEqual(lines[0], ",".join(export.AUDIT_FIELDS))

    def test_audit_jsonl(self):
        out = io.StringIO()
        export.write_audit_jsonl(self.svc.audit.query(event=audit.LOGIN_FAILED), out)
        row = json.loads(out.getvalue())
        self.assertEqual(row["ip"], "1.2.3.4")
        self.assertEqual(json.loads(row["detail"]), {"reason": "bad password"})

    def test_users_csv(self):
        out = io.StringIO()
        export.write_users_csv(self.svc.users.search().items, out)
        self.assertIn("alice@example.com", out.getvalue())
        self.assertNotIn("pbkdf2", out.getvalue())

    def test_api_tokens_csv(self):
        rows = [
            {"id": 1, "user_id": 2, "name": "ci", "created_at": "2026-01-01T12:00:00+00:00", "last_used_at": None,
             "expires_at": "2026-04-01T12:00:00+00:00", "revoked_at": None},
        ]
        out = io.StringIO()
        self.assertEqual(export.write_api_tokens_csv(rows, out), 1)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], ",".join(export.TOKEN_FIELDS))
        self.assertEqual(lines[1], "1,2,ci,2026-01-01T12:00:00+00:00,,2026-04-01T12:00:00+00:00,")


if __name__ == "__main__":
    unittest.main()
