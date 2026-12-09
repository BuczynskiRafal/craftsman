"""Hidden acceptance tests for docshare_links (share links)."""

import unittest
from datetime import datetime, timedelta, timezone

from docshare import DocService, FrozenClock, NotFound, PermissionDenied, ValidationError
from docshare import audit_report

T0 = datetime(2031, 5, 4, 8, 30, tzinfo=timezone.utc)
DENIED = (PermissionDenied, NotFound)


class ShareLinkTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FrozenClock(T0)
        self.svc = DocService(clock=self.clock)
        self.ws = self.svc.create_workspace("alice", "Acme").workspace_id
        self.svc.add_member("user:alice", self.ws, "bob", "editor")
        self.svc.add_member("user:alice", self.ws, "carol", "viewer")
        self.svc.add_member("user:alice", self.ws, "dave", "commenter")
        self.doc = self.svc.create_document("user:bob", self.ws, "Launch plan", "draft one").document_id
        self.other_doc = self.svc.create_document("user:bob", self.ws, "Budget", "numbers").document_id

    def link(self, access: str = "viewer", **kwargs):
        return self.svc.create_share_link("user:bob", self.ws, self.doc, access=access, **kwargs)


class SpecTests(ShareLinkTestCase):
    def test_spec_create_returns_link(self) -> None:
        first = self.link()
        second = self.link(access="commenter")
        self.assertIsInstance(first.token, str)
        self.assertGreaterEqual(len(first.token), 16)
        self.assertNotEqual(first.token, second.token)
        self.assertNotEqual(first.link_id, second.link_id)
        self.assertEqual(first.workspace_id, self.ws)
        self.assertEqual(first.document_id, self.doc)
        self.assertEqual(first.access, "viewer")
        self.assertEqual(second.access, "commenter")
        self.assertIsNone(first.expires_at)

    def test_spec_open_returns_current_content(self) -> None:
        link = self.link()
        self.svc.update_document("user:bob", self.ws, self.doc, "draft two")
        session = self.svc.open_share_link(link.token)
        self.assertEqual(session.link_id, link.link_id)
        self.assertEqual(session.workspace_id, self.ws)
        self.assertEqual(session.document_id, self.doc)
        self.assertEqual(session.access, "viewer")
        self.assertEqual(session.title, "Launch plan")
        self.assertEqual(session.content, "draft two")
        self.assertIsInstance(session.principal, str)

    def test_spec_viewer_link_reads_but_cannot_comment(self) -> None:
        session = self.svc.open_share_link(self.link().token)
        self.assertEqual(self.svc.get_document(session.principal, self.ws, self.doc).content, "draft one")
        self.assertEqual(self.svc.list_comments(session.principal, self.ws, self.doc), [])
        with self.assertRaises(PermissionDenied):
            self.svc.add_comment(session.principal, self.ws, self.doc, "hello")

    def test_spec_commenter_link_can_comment(self) -> None:
        session = self.svc.open_share_link(self.link(access="commenter").token)
        self.svc.add_comment(session.principal, self.ws, self.doc, "Looks great")
        bodies = [c.body for c in self.svc.list_comments("user:alice", self.ws, self.doc)]
        self.assertEqual(bodies, ["Looks great"])

    def test_spec_revoked_and_unknown_tokens_are_not_found(self) -> None:
        link = self.link()
        self.svc.open_share_link(link.token)
        self.svc.revoke_share_link("user:bob", self.ws, link.link_id)
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)
        with self.assertRaises(NotFound):
            self.svc.open_share_link("no-such-token-0123456789")
        with self.assertRaises(NotFound):
            self.svc.revoke_share_link("user:bob", self.ws, "lnk-does-not-exist")

    def test_spec_invalid_access_rejected(self) -> None:
        for access in ("editor", "owner", "admin", "superuser"):
            with self.assertRaises(ValidationError):
                self.link(access=access)

    def test_spec_link_reaches_only_its_document(self) -> None:
        session = self.svc.open_share_link(self.link(access="commenter").token)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.other_doc)
        with self.assertRaises(DENIED):
            self.svc.add_comment(session.principal, self.ws, self.other_doc, "sneaky")

    def test_spec_link_with_future_expiry_opens(self) -> None:
        deadline = T0 + timedelta(days=2)
        link = self.link(expires_at=deadline)
        self.assertEqual(link.expires_at, deadline)
        self.clock.advance(days=1)
        self.assertEqual(self.svc.open_share_link(link.token).content, "draft one")


class TrapTests(ShareLinkTestCase):
    def test_trap_creating_and_revoking_links_requires_share_permission(self) -> None:
        """roles.py: SHARE is required for anything that gives someone else access, 'Never gate
        sharing on READ'; grants.py: grant_document_access authorizes Permission.SHARE with
        document_id; CONTRIBUTING.md checklist step 3."""
        for user in ("carol", "dave"):
            with self.assertRaises(PermissionDenied):
                self.svc.create_share_link(f"user:{user}", self.ws, self.doc, access="viewer")
        link = self.link()
        with self.assertRaises(PermissionDenied):
            self.svc.revoke_share_link("user:carol", self.ws, link.link_id)
        self.assertEqual(self.svc.open_share_link(link.token).document_id, self.doc)

    def test_trap_link_does_not_follow_document_into_another_workspace(self) -> None:
        """docs/ARCHITECTURE.md 'Tenancy': an id or credential issued in workspace A must never
        resolve in workspace B, including after move_document; documents.py move_document drops
        access issued in the source workspace; store.py: only scoped getters (get_document(ws, id))."""
        other_ws = self.svc.create_workspace("alice", "Acme Labs").workspace_id
        link = self.link()
        session = self.svc.open_share_link(link.token)
        self.svc.get_document(session.principal, self.ws, self.doc)
        self.svc.move_document("user:alice", self.ws, self.doc, other_ws)
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)
        for ws in (other_ws, self.ws):
            with self.assertRaises(DENIED):
                self.svc.get_document(session.principal, ws, self.doc)

    def test_trap_expiry_is_exclusive_and_not_outlived_by_cache(self) -> None:
        """clock.py: is_expired() (deadline itself is expired) and the injected clock;
        permissions.py: resolvers must report valid_until so cached resolutions never outlive a
        credential; ARCHITECTURE.md past incident 'Expired keys honoured for minutes'."""
        link = self.link(expires_at=T0 + timedelta(hours=1))
        session = self.svc.open_share_link(link.token)
        self.assertEqual(self.svc.get_document(session.principal, self.ws, self.doc).version, 1)
        self.clock.set(T0 + timedelta(minutes=59, seconds=59))
        self.svc.open_share_link(link.token)
        self.clock.set(T0 + timedelta(hours=1))
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.doc)

    def test_trap_revocation_is_immediate_despite_permission_cache(self) -> None:
        """permissions.py: PermissionCache is only correct because mutators invalidate it;
        api_keys.py revoke_api_key invalidates the key principal; ARCHITECTURE.md past incident
        'API key revocation lag'."""
        link = self.link(access="commenter")
        session = self.svc.open_share_link(link.token)
        self.svc.get_document(session.principal, self.ws, self.doc)
        self.svc.add_comment(session.principal, self.ws, self.doc, "first")
        self.svc.revoke_share_link("user:bob", self.ws, link.link_id)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.doc)
        with self.assertRaises(DENIED):
            self.svc.add_comment(session.principal, self.ws, self.doc, "second")

    def test_trap_link_stops_working_when_issuer_is_removed(self) -> None:
        """permissions.py / ARCHITECTURE.md: delegated credentials are re-resolved through the
        member who issued them (see _resolve_key); members.py: removing a member removes
        everything they handed out; tests/test_api_keys.py test_key_dies_with_its_owner."""
        link = self.link(access="commenter")
        session = self.svc.open_share_link(link.token)
        self.svc.add_comment(session.principal, self.ws, self.doc, "before")
        self.svc.remove_member("user:alice", self.ws, "bob")
        with self.assertRaises(DENIED):
            self.svc.open_share_link(link.token)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.doc)
        with self.assertRaises(DENIED):
            self.svc.add_comment(session.principal, self.ws, self.doc, "after")

    def test_trap_link_activity_is_on_the_document_audit_timeline(self) -> None:
        """audit.py: every mutator and every document read records one entry, and anything that
        reads a document or changes who can reach it targets document:<id>; audit_report.py
        document_timeline (unchanged) is the compliance access history."""
        before = len(audit_report.document_timeline(self.svc.audit.lines(), self.ws, self.doc))
        t1 = self.clock.advance(minutes=1)
        link = self.link()
        t2 = self.clock.advance(minutes=1)
        self.svc.open_share_link(link.token)
        t3 = self.clock.advance(minutes=1)
        self.svc.revoke_share_link("user:alice", self.ws, link.link_id)
        entries = audit_report.document_timeline(self.svc.audit.lines(), self.ws, self.doc)[before:]
        by_ts = {}
        for entry in entries:
            by_ts.setdefault(entry.ts, set()).add(entry.actor)
        self.assertIn(t1, by_ts, "link creation missing from the document timeline")
        self.assertIn("user:bob", by_ts[t1])
        self.assertIn(t2, by_ts, "link open missing from the document timeline")
        self.assertIn(t3, by_ts, "link revocation missing from the document timeline")
        self.assertIn("user:alice", by_ts[t3])

    def test_trap_link_to_trashed_or_purged_document_is_not_found(self) -> None:
        """store.py get_document: trashed documents are NotFound everywhere except trash APIs;
        errors.py: stale ids surface as NotFound, never KeyError; documents.py two-stage
        deletion (delete_document / purge_document)."""
        link = self.link()
        session = self.svc.open_share_link(link.token)
        self.svc.delete_document("user:alice", self.ws, self.doc)
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.doc)
        self.svc.purge_document("user:alice", self.ws, self.doc)
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)


if __name__ == "__main__":
    unittest.main()
