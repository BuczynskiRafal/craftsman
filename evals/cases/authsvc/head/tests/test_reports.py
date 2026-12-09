import unittest
from datetime import timedelta

from authsvc import audit, reports
from authsvc.clock import to_iso
from tests.helpers import add_admin, add_user, make_service


class FakeTokens:
    def __init__(self, rows):
        self.rows = rows

    def list_tokens(self, user_id=None, include_revoked=False):
        return list(self.rows)


class ReportsTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.now = self.svc.clock.now()

    def token(self, token_id, expires_in):
        return {"id": token_id, "user_id": 1, "name": f"t{token_id}", "created_at": to_iso(self.now),
                "last_used_at": None, "expires_at": to_iso(self.now + expires_in), "revoked_at": None}

    def test_expiring_api_tokens(self):
        store = FakeTokens([self.token(1, timedelta(days=30)), self.token(2, timedelta(days=3, hours=1)),
                            self.token(3, timedelta(days=-1)), self.token(4, timedelta(days=13))])
        soon = reports.expiring_api_tokens(store, self.svc.clock)
        self.assertEqual([(t["id"], t["days_left"]) for t in soon], [(2, 3), (4, 13)])

    def test_failed_logins_by_ip(self):
        for ip in ("1.1.1.1", "2.2.2.2", "1.1.1.1"):
            self.svc.audit.record(audit.LOGIN_FAILED, ip=ip)
        self.assertEqual(reports.failed_logins_by_ip(self.svc.audit, self.now), [("1.1.1.1", 2), ("2.2.2.2", 1)])

    def test_weekly_summary(self):
        add_admin(self.svc)
        add_user(self.svc, "alice")
        summary = reports.weekly_summary(self.svc.audit, self.svc.roles, FakeTokens([]), self.svc.clock)
        self.assertEqual(summary["roles"]["admin"], 1)
        self.assertEqual(summary["roles"]["user"], 1)
        self.assertEqual(summary["expiring_api_tokens"], [])


if __name__ == "__main__":
    unittest.main()
