import unittest
from datetime import timedelta

from authsvc import cleanup
from authsvc.clock import to_iso
from tests.helpers import add_user, make_service


class CleanupTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.user = add_user(self.svc, "alice")
        self.now = self.svc.clock.now()

    def insert_session(self, token_hash, expires_in, revoked_ago=None):
        revoked = None if revoked_ago is None else to_iso(self.now - revoked_ago)
        self.svc.db.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, last_seen_at, expires_at, revoked_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (token_hash, self.user.id, to_iso(self.now), to_iso(self.now), to_iso(self.now + expires_in), revoked),
        )

    def remaining(self):
        return sorted(r["token_hash"] for r in self.svc.db.query("SELECT token_hash FROM sessions"))

    def test_purges_ended_sessions_only(self):
        self.insert_session("live", timedelta(days=3))
        self.insert_session("just-expired", timedelta(hours=-2))
        self.insert_session("long-expired", timedelta(days=-3))
        self.insert_session("revoked-long-ago", timedelta(days=3), revoked_ago=timedelta(days=2))
        self.insert_session("revoked-just-now", timedelta(days=3), revoked_ago=timedelta(minutes=5))
        counts = cleanup.purge(self.svc.db, self.svc.clock, self.svc.settings)
        self.assertEqual(counts["sessions"], 2)
        self.assertEqual(self.remaining(), ["just-expired", "live", "revoked-just-now"])

    def test_purges_old_audit_and_rate_limits(self):
        self.svc.audit.record("x")
        self.svc.limiter.hit("k", 5, timedelta(minutes=1))
        self.svc.clock.advance(days=400)
        counts = cleanup.purge(self.svc.db, self.svc.clock, self.svc.settings)
        self.assertGreaterEqual(counts["audit_log"], 1)
        self.assertEqual(counts["rate_limits"], 1)

    def test_revoked_api_tokens_kept_for_a_month(self):
        _, record = self.svc.api_tokens.create(self.user.id, "x")
        self.svc.api_tokens.revoke(record.id)
        self.svc.clock.advance(days=10)
        self.assertEqual(cleanup.purge(self.svc.db, self.svc.clock, self.svc.settings)["api_tokens"], 0)
        self.svc.clock.advance(days=21)
        self.assertEqual(cleanup.purge(self.svc.db, self.svc.clock, self.svc.settings)["api_tokens"], 1)


if __name__ == "__main__":
    unittest.main()
