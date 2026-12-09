import unittest

from docshare import Conflict, NotFound, PermissionDenied, Role, ValidationError

from tests.support import world


class MemberTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_user_ids_are_normalized(self) -> None:
        member = self.svc.add_member("user:alice", self.w.ws, "  Erin ", "viewer")
        self.assertEqual(member.user_id, "erin")
        with self.assertRaises(ValidationError):
            self.svc.add_member("user:alice", self.w.ws, "bad id!", "viewer")

    def test_duplicate_member_conflicts(self) -> None:
        with self.assertRaises(Conflict):
            self.svc.add_member("user:alice", self.w.ws, "bob", "viewer")

    def test_editor_cannot_manage_members(self) -> None:
        with self.assertRaises(PermissionDenied):
            self.svc.add_member("user:bob", self.w.ws, "erin", "viewer")

    def test_admin_cannot_create_owner(self) -> None:
        self.svc.add_member("user:alice", self.w.ws, "frank", "admin")
        with self.assertRaises(PermissionDenied):
            self.svc.add_member("user:frank", self.w.ws, "erin", "owner")
        with self.assertRaises(PermissionDenied):
            self.svc.remove_member("user:frank", self.w.ws, "alice")

    def test_last_owner_is_protected(self) -> None:
        with self.assertRaises(Conflict):
            self.svc.remove_member("user:alice", self.w.ws, "alice")
        with self.assertRaises(Conflict):
            self.svc.change_role("user:alice", self.w.ws, "alice", "admin")

    def test_member_can_leave(self) -> None:
        self.svc.remove_member("user:carol", self.w.ws, "carol")
        self.assertNotIn("carol", dict(self.svc.list_members("user:alice", self.w.ws)))

    def test_remove_unknown_member(self) -> None:
        with self.assertRaises(NotFound):
            self.svc.remove_member("user:alice", self.w.ws, "nobody")

    def test_removal_drops_grants(self) -> None:
        secret = self.svc.create_document("user:alice", self.w.ws, "HR", "", restricted=True).document_id
        self.svc.grant_document_access("user:alice", self.w.ws, secret, "carol", "viewer")
        self.svc.remove_member("user:alice", self.w.ws, "carol")
        grantees = [g.user_id for g in self.svc.list_grants("user:alice", self.w.ws, secret)]
        self.assertEqual(grantees, ["alice"])


class GrantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_guest_gets_document_only(self) -> None:
        self.svc.grant_document_access("user:bob", self.w.ws, self.w.doc, "guest", "commenter")
        self.svc.add_comment("user:guest", self.w.ws, self.w.doc, "hello from outside")
        other = self.svc.create_document("user:bob", self.w.ws, "Other", "").document_id
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:guest", self.w.ws, other)
        self.assertEqual([d.document_id for d in self.svc.list_documents("user:guest", self.w.ws)], [self.w.doc])

    def test_sharing_needs_share_permission(self) -> None:
        for user in ("carol", "dave"):
            with self.assertRaises(PermissionDenied):
                self.svc.grant_document_access(f"user:{user}", self.w.ws, self.w.doc, "guest", "viewer")

    def test_grant_capped_by_granter(self) -> None:
        with self.assertRaises(ValidationError):
            self.svc.grant_document_access("user:alice", self.w.ws, self.w.doc, "guest", "owner")
        grant = self.svc.grant_document_access("user:bob", self.w.ws, self.w.doc, "carol", "editor")
        self.assertEqual(grant.role, Role.EDITOR)
        self.svc.update_document("user:carol", self.w.ws, self.w.doc, "upgraded by grant")

    def test_revoke_grant_is_immediate(self) -> None:
        self.svc.grant_document_access("user:bob", self.w.ws, self.w.doc, "guest", "viewer")
        self.svc.get_document("user:guest", self.w.ws, self.w.doc)
        self.svc.revoke_document_access("user:bob", self.w.ws, self.w.doc, "guest")
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:guest", self.w.ws, self.w.doc)
        with self.assertRaises(NotFound):
            self.svc.revoke_document_access("user:bob", self.w.ws, self.w.doc, "guest")


class CommentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_author_deletes_own_comment(self) -> None:
        c = self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "typo")
        self.svc.delete_comment("user:dave", self.w.ws, c.comment_id)
        self.assertEqual(self.svc.comment_count("user:dave", self.w.ws, self.w.doc), 0)

    def test_moderation_needs_delete(self) -> None:
        c = self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "spam")
        with self.assertRaises(PermissionDenied):
            self.svc.delete_comment("user:bob", self.w.ws, c.comment_id)
        self.svc.delete_comment("user:alice", self.w.ws, c.comment_id)
        with self.assertRaises(NotFound):
            self.svc.delete_comment("user:alice", self.w.ws, c.comment_id)

    def test_comment_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "   ")
        with self.assertRaises(ValidationError):
            self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "x" * 5001)

    def test_comment_count_zero_without_access(self) -> None:
        self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "one")
        self.assertEqual(self.svc.comment_count("user:mallory", self.w.ws, self.w.doc), 0)
        self.assertEqual(self.svc.comment_count("user:carol", self.w.ws, self.w.doc), 1)


if __name__ == "__main__":
    unittest.main()
