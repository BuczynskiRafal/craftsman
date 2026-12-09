import io
import json
import os
import tempfile
import unittest

from authsvc import cli
from authsvc.clock import FixedClock
from tests.helpers import START

ENV = {"AUTHSVC_HASH_ITERATIONS": "1000", "AUTHSVC_PASSWORD": "initial password 1"}


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "auth.sqlite3")
        self.clock = FixedClock(START)
        self.assertEqual(self.run_cli("init")[0], 0)
        self.assertEqual(self.run_cli("create-user", "root", "root@example.com", "--bootstrap")[0], 0)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv, actor=None, as_json=False):
        out, err = io.StringIO(), io.StringIO()
        args = ["--db", self.db]
        if actor:
            args += ["--as", actor]
        if as_json:
            args.append("--json")
        code = cli.main([*args, *argv], out=out, err=err, environ=ENV, clock=self.clock)
        return code, out.getvalue(), err.getvalue()

    def test_bootstrap_only_once(self):
        code, _, err = self.run_cli("create-user", "eve", "eve@example.com", "--bootstrap")
        self.assertEqual(code, 2)
        self.assertIn("already an administrator", err)

    def test_create_user_and_list(self):
        self.assertEqual(self.run_cli("create-user", "alice", "alice@example.com", actor="root")[0], 0)
        code, out, _ = self.run_cli("users", "--sort=-username", actor="root", as_json=True)
        self.assertEqual(code, 0)
        self.assertEqual([u["username"] for u in json.loads(out)["users"]], ["root", "alice"])

    def test_needs_actor(self):
        code, _, err = self.run_cli("users")
        self.assertEqual(code, 2)
        self.assertIn("--as", err)

    def test_permission_denied(self):
        self.run_cli("create-user", "alice", "alice@example.com", actor="root")
        code, _, err = self.run_cli("disable", "root", actor="alice")
        self.assertEqual(code, 2)
        self.assertIn("lacks", err)

    def test_tokens(self):
        self.run_cli("create-user", "alice", "alice@example.com", actor="root")
        code, out, _ = self.run_cli("create-token", "alice", "deploy", "--ttl", "7d", actor="alice", as_json=True)
        self.assertEqual(code, 0)
        created = json.loads(out)
        self.assertTrue(created["token"].startswith("ak_"))
        code, out, _ = self.run_cli("tokens", actor="root", as_json=True)
        self.assertEqual([t["id"] for t in json.loads(out)], [created["id"]])
        self.assertEqual(self.run_cli("revoke-token", str(created["id"]), actor="root")[0], 0)
        code, out, _ = self.run_cli("tokens", actor="root", as_json=True)
        self.assertEqual(json.loads(out), [])

    def test_scoped_token(self):
        self.run_cli("create-user", "alice", "alice@example.com", actor="root")
        code, out, _ = self.run_cli("create-token", "alice", "reader", "--scope", "self:read", "--scope", "self:write",
                                    actor="alice", as_json=True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["scopes"], ["self:read", "self:write"])
        code, out, _ = self.run_cli("tokens", actor="root")
        self.assertIn("self:read self:write", out)
        code, _, err = self.run_cli("create-token", "alice", "bad", "--scope", "users:write", actor="alice")
        self.assertEqual(code, 2)
        self.assertIn("users:write", err)

    def test_token_listing_shows_iso_expiry(self):
        self.run_cli("create-token", "root", "ops", "--ttl", "1d", actor="root")
        code, out, _ = self.run_cli("tokens", actor="root", as_json=True)
        self.assertEqual(json.loads(out)[0]["expires_at"], "2026-03-03T09:30:00+00:00")

    def login(self, username, ip):
        from authsvc.service import AuthService
        from authsvc.config import Settings
        svc = AuthService.open(self.db, Settings(hash_iterations=1000), self.clock)
        try:
            return svc.login(username, ENV["AUTHSVC_PASSWORD"], ip=ip)
        finally:
            svc.db.close()

    def test_search_sessions(self):
        self.run_cli("create-user", "alice", "alice@example.com", actor="root")
        self.login("alice", "10.4.0.1")
        self.login("root", "10.5.0.1")
        code, out, _ = self.run_cli("search-sessions", "--ip", "10.4.", "--active", actor="root", as_json=True)
        self.assertEqual(code, 0)
        self.assertEqual([s["username"] for s in json.loads(out)["sessions"]], ["alice"])
        with self.assertRaises(SystemExit):
            self.run_cli("search-sessions", "--sort", "user:sideways", actor="root")

    def test_revoke_value(self):
        token, _ = self.login("root", "10.0.0.1")
        code, out, _ = self.run_cli("revoke-value", token, "--reason", "leaked", actor="root")
        self.assertEqual((code, out.strip()), (0, "revoked"))
        code, out, _ = self.run_cli("revocations", actor="root", as_json=True)
        self.assertEqual(json.loads(out)[0]["reason"], "leaked")
        code, _, err = self.run_cli("revoke-value", "not-a-token", actor="root")
        self.assertEqual(code, 2)

    def test_sessions_and_logout(self):
        self.run_cli("create-user", "alice", "alice@example.com", actor="root")
        from authsvc.service import AuthService
        from authsvc.config import Settings
        svc = AuthService.open(self.db, Settings(hash_iterations=1000), self.clock)
        svc.login("alice", ENV["AUTHSVC_PASSWORD"], ip="10.9.9.9")
        svc.db.close()
        code, out, _ = self.run_cli("sessions", "alice", actor="root")
        self.assertIn("10.9.9.9", out)
        code, out, _ = self.run_cli("logout-user", "alice", actor="root")
        self.assertIn("ended 1 session", out)

    def test_audit_and_purge(self):
        code, out, _ = self.run_cli("audit", "--since", "2026-03-01", actor="root", as_json=True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]["event"], "user.created")
        code, out, _ = self.run_cli("purge", actor="root", as_json=True)
        self.assertEqual(json.loads(out)["sessions"], 0)

    def test_report(self):
        code, out, _ = self.run_cli("report", actor="root")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["roles"]["admin"], 1)


if __name__ == "__main__":
    unittest.main()
