import unittest

from authsvc import audit
from authsvc.admin import AdminService
from authsvc.errors import AccountDisabled, PermissionDenied, TokenRevoked, ValidationError
from tests.helpers import PASSWORD, add_admin, add_user, make_service


class AdminTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.admin = AdminService(self.svc)
        self.root = add_admin(self.svc)
        self.alice = add_user(self.svc, "alice")
        self.support = add_user(self.svc, "sam", role="support")

    def test_permissions_are_checked(self):
        with self.assertRaises(PermissionDenied):
            self.admin.disable_user(self.alice.id, self.root.id)
        with self.assertRaises(PermissionDenied):
            self.admin.grant_role(self.support.id, self.alice.id, "admin")
        with self.assertRaises(PermissionDenied):
            self.admin.list_users(999)

    def test_disable_ends_everything(self):
        session_token, _ = self.svc.login("alice", PASSWORD)
        api_token, _ = self.svc.create_api_token(self.alice.id, "x")
        refresh = self.svc.issue_refresh_token(session_token, "cli")
        ended = self.admin.disable_user(self.root.id, self.alice.id)
        self.assertEqual(ended, {"sessions": 1, "api_tokens": 1, "refresh_tokens": 1})
        with self.assertRaises(TokenRevoked):
            self.svc.authenticate_session(session_token)
        with self.assertRaises(TokenRevoked):
            self.svc.refresh(refresh, "cli")
        with self.assertRaises(AccountDisabled):
            self.svc.login("alice", PASSWORD)
        self.admin.enable_user(self.root.id, self.alice.id)
        self.svc.login("alice", PASSWORD)

    def test_force_logout_by_support(self):
        self.svc.login("alice", PASSWORD)
        self.svc.login("alice", PASSWORD)
        self.assertEqual(self.admin.force_logout(self.support.id, self.alice.id), 2)
        entry = self.svc.audit.query(event=audit.SESSIONS_REVOKED_ALL)[0]
        self.assertEqual((entry.actor_id, entry.subject_id), (self.support.id, self.alice.id))

    def test_reset_password(self):
        token, _ = self.svc.login("alice", PASSWORD)
        temporary = self.admin.reset_password(self.root.id, self.alice.id)
        with self.assertRaises(TokenRevoked):
            self.svc.authenticate_session(token)
        self.svc.login("alice", temporary)

    def test_roles(self):
        self.assertTrue(self.admin.grant_role(self.root.id, self.alice.id, "auditor"))
        self.assertTrue(self.admin.revoke_role(self.root.id, self.alice.id, "auditor"))
        self.assertFalse(self.admin.revoke_role(self.root.id, self.alice.id, "auditor"))

    def test_user_sessions_and_revoke(self):
        _, a = self.svc.login("alice", PASSWORD)
        _, b = self.svc.login("alice", PASSWORD)
        self.assertEqual({s.id for s in self.admin.user_sessions(self.support.id, self.alice.id)}, {a.id, b.id})
        self.assertTrue(self.admin.revoke_session(self.support.id, a.id))
        self.assertEqual([s.id for s in self.admin.user_sessions(self.support.id, self.alice.id)], [b.id])

    def test_list_users_and_tokens(self):
        page = self.admin.list_users(self.support.id, sort="-username")
        self.assertEqual([u.username for u in page.items], ["sam", "root", "alice"])
        self.svc.create_api_token(self.alice.id, "x")
        self.assertEqual(len(self.admin.api_tokens(self.support.id)), 1)

    def test_search_sessions(self):
        self.svc.login("alice", PASSWORD, ip="10.0.0.1")
        self.svc.login("root", PASSWORD, ip="10.0.0.2")
        page = self.admin.search_sessions(self.support.id, ip_prefix="10.0.0.", sort="user:asc")
        self.assertEqual([row.username for row in page.items], ["alice", "root"])
        with self.assertRaises(PermissionDenied):
            self.admin.search_sessions(self.alice.id)
        with self.assertRaises(ValidationError):
            self.admin.search_sessions(self.support.id, colour="red")

    def test_disable_revokes_token_families(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.svc.issue_refresh_token(token, "cli")
        self.admin.disable_user(self.root.id, self.alice.id)
        self.assertTrue(all(f.revoked_at for f in self.admin.token_families(self.support.id, self.alice.id)))

    def test_revoke_family_by_support(self):
        token, _ = self.svc.login("alice", PASSWORD)
        refresh = self.svc.issue_refresh_token(token, "cli")
        family = self.admin.token_families(self.support.id, self.alice.id)[0]
        self.assertTrue(self.admin.revoke_family(self.support.id, family.id))
        with self.assertRaises(TokenRevoked):
            self.svc.refresh(refresh, "cli")
        entry = self.svc.audit.query(event=audit.FAMILY_REVOKED)[0]
        self.assertEqual((entry.actor_id, entry.subject_id), (self.support.id, self.alice.id))

    def test_revoke_token_value(self):
        token, _ = self.svc.login("alice", PASSWORD)
        with self.assertRaises(PermissionDenied):
            self.admin.revoke_token_value(self.support.id, token)
        self.assertTrue(self.admin.revoke_token_value(self.root.id, token, "found in a paste"))
        with self.assertRaises(TokenRevoked):
            self.svc.authenticate_session(token)

    def test_audit_entries_need_permission(self):
        with self.assertRaises(PermissionDenied):
            self.admin.audit_entries(self.alice.id)
        self.assertTrue(self.admin.audit_entries(self.support.id, event=audit.USER_CREATED))


if __name__ == "__main__":
    unittest.main()
