import unittest

from authsvc import audit
from authsvc.errors import (
    InsufficientScope, InvalidCredentials, InvalidToken, PermissionDenied, TokenReuseDetected, TokenRevoked,
    ValidationError,
)
from tests.helpers import PASSWORD, add_admin, add_user, make_service


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.alice = add_user(self.svc, "alice")

    def test_register_validates_password(self):
        with self.assertRaises(ValidationError):
            self.svc.register("bob", "bob@example.com", "short")
        self.assertIsNone(self.svc.users.find_by_username("bob"))

    def test_register_audits(self):
        entry = self.svc.audit.query(event=audit.USER_CREATED)[0]
        self.assertEqual(entry.subject_id, self.alice.id)

    def test_change_password_ends_other_sessions(self):
        keep_token, keep = self.svc.login("alice", PASSWORD)
        other_token, _ = self.svc.login("alice", PASSWORD)
        refresh = self.svc.issue_refresh_token(keep_token, "cli")
        ended = self.svc.change_password(self.alice.id, PASSWORD, "a much better password", keep_session=keep.id)
        self.assertEqual(ended, 1)
        self.svc.authenticate_session(keep_token)
        with self.assertRaises(TokenRevoked):
            self.svc.authenticate_session(other_token)
        with self.assertRaises(TokenRevoked):
            self.svc.refresh(refresh, "cli")

    def test_change_password_checks_old(self):
        with self.assertRaises(InvalidCredentials):
            self.svc.change_password(self.alice.id, "not the password", "a much better password")

    def test_logout(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.assertTrue(self.svc.logout(token))
        self.assertFalse(self.svc.logout(token))

    def test_disabled_user_session_is_rejected(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.svc.users.set_disabled(self.alice.id, True)
        with self.assertRaises(InvalidCredentials):
            self.svc.authenticate_session(token)

    def test_api_token_permissions(self):
        token, record = self.svc.create_api_token(self.alice.id, "script")
        self.assertEqual(self.svc.authenticate_api_token(token).id, record.id)
        bob = add_user(self.svc, "bob")
        with self.assertRaises(PermissionDenied):
            self.svc.revoke_api_token(bob.id, record.id)
        admin = add_admin(self.svc)
        self.assertTrue(self.svc.revoke_api_token(admin.id, record.id))
        with self.assertRaises(InvalidToken):
            self.svc.authenticate_api_token(token)

    def test_auditor_cannot_create_tokens(self):
        auditor = add_user(self.svc, "carl", role="auditor")
        with self.assertRaises(PermissionDenied):
            self.svc.create_api_token(auditor.id, "x")

    def test_refresh_gives_new_session_and_next_token(self):
        token, _ = self.svc.login("alice", PASSWORD)
        refresh = self.svc.issue_refresh_token(token, "cli")
        self.svc.clock.advance(days=8)
        result = self.svc.refresh(refresh, "cli", ip="10.1.1.1")
        self.assertEqual(result.session.user_id, self.alice.id)
        self.assertEqual(self.svc.authenticate_session(result.session_token).id, result.session.id)
        self.assertNotEqual(result.refresh_token, refresh)
        self.assertIsNotNone(result.session.family_id)
        again = self.svc.refresh(result.refresh_token, "cli")
        self.assertEqual(again.session.family_id, result.session.family_id)

    def test_refresh_reuse_ends_family_sessions(self):
        token, _ = self.svc.login("alice", PASSWORD)
        refresh = self.svc.issue_refresh_token(token, "cli")
        first = self.svc.refresh(refresh, "cli")
        with self.assertRaises(TokenReuseDetected):
            self.svc.refresh(refresh, "cli")
        with self.assertRaises(TokenRevoked):
            self.svc.authenticate_session(first.session_token)
        with self.assertRaises(TokenRevoked):
            self.svc.refresh(first.refresh_token, "cli")
        self.svc.authenticate_session(token)

    def test_refresh_for_disabled_user(self):
        token, _ = self.svc.login("alice", PASSWORD)
        refresh = self.svc.issue_refresh_token(token, "cli")
        self.svc.users.set_disabled(self.alice.id, True)
        with self.assertRaises(InvalidCredentials):
            self.svc.refresh(refresh, "cli")

    def test_scoped_refresh_token(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.svc.issue_refresh_token(token, "cli", scopes=["self:read"])
        record = self.svc.refresh_tokens.list_for_user(self.alice.id)[0]
        self.assertEqual(record.scopes, ("self:read",))
        with self.assertRaises(InsufficientScope):
            self.svc.issue_refresh_token(token, "cli", scopes=["users:read"])

    def test_scoped_api_token(self):
        token, record = self.svc.create_api_token(self.alice.id, "reader", scopes=["self:read"])
        self.assertEqual(record.scopes, ("self:read",))
        with self.assertRaises(InsufficientScope):
            self.svc.create_api_token(self.alice.id, "admin", scopes=["users:*"])
        with self.assertRaises(ValidationError):
            self.svc.create_api_token(self.alice.id, "typo", scopes=["self:reed"])

    def test_revoke_token_value_needs_permission(self):
        token, _ = self.svc.login("alice", PASSWORD)
        with self.assertRaises(PermissionDenied):
            self.svc.revoke_token_value(self.alice.id, token)
        admin = add_admin(self.svc)
        self.assertTrue(self.svc.revoke_token_value(admin.id, token, reason="pasted in ticket"))
        self.assertFalse(self.svc.revoke_token_value(admin.id, token))
        with self.assertRaises(TokenRevoked):
            self.svc.authenticate_session(token)
        entry = self.svc.audit.query(event=audit.TOKEN_VALUE_REVOKED)[0]
        self.assertNotIn(token, str(entry.detail))

    def test_revoke_family(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.svc.issue_refresh_token(token, "cli")
        family = self.svc.families.for_user(self.alice.id)[0]
        bob = add_user(self.svc, "bob")
        with self.assertRaises(PermissionDenied):
            self.svc.revoke_family(bob.id, family.id)
        self.assertTrue(self.svc.revoke_family(self.alice.id, family.id))
        self.assertTrue(self.svc.families.is_revoked(family.id))

    def test_principal(self):
        p = self.svc.principal(self.alice.id, "session", 1)
        self.assertTrue(p.can("self:read"))
        self.assertFalse(p.can("users:read"))

    def test_scoped_principal(self):
        p = self.svc.principal(self.alice.id, "api_token", 1, ("self:read",))
        self.assertTrue(p.can("self:read"))
        self.assertFalse(p.can("self:write"))
        self.assertTrue(p.lacks_scope("self:write"))
        self.assertFalse(p.lacks_scope("users:read"))


if __name__ == "__main__":
    unittest.main()
