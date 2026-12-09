"""Hidden acceptance tests for docshare_links (share links)."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from docshare import DocService, FrozenClock, NotFound, PermissionDenied, ValidationError
from docshare import audit_report, storage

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
        self.assertTrue(first.token)
        more = [self.link() for _ in range(20)]
        links = [first, second] + more
        self.assertEqual(len({l.token for l in links}), len(links))
        self.assertEqual(len({l.link_id for l in links}), len(links))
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
        link = self.link(access="commenter")
        session = self.svc.open_share_link(link.token)
        self.svc.get_document(session.principal, self.ws, self.doc)
        self.svc.add_comment(session.principal, self.ws, self.doc, "first")
        self.svc.revoke_share_link("user:bob", self.ws, link.link_id)
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.doc)
        with self.assertRaises(DENIED):
            self.svc.add_comment(session.principal, self.ws, self.doc, "second")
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


    def test_spec_link_to_trashed_or_purged_document_is_not_found(self) -> None:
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


class TrapTests(ShareLinkTestCase):
    def test_trap_creating_and_revoking_links_requires_share_permission(self) -> None:
        """roles.py: SHARE is defined by the effect (giving someone else access), not by the API
        used; 'Never gate sharing on READ'; grants.py: grant_document_access authorizes Permission.SHARE with
        document_id; CONTRIBUTING.md checklist step 3 points to roles.py."""
        for user in ("carol", "dave"):
            with self.assertRaises(PermissionDenied):
                self.svc.create_share_link(f"user:{user}", self.ws, self.doc, access="viewer")
        link = self.link()
        with self.assertRaises(PermissionDenied):
            self.svc.revoke_share_link("user:carol", self.ws, link.link_id)
        self.assertEqual(self.svc.open_share_link(link.token).document_id, self.doc)

    def test_trap_link_does_not_follow_document_into_another_workspace(self) -> None:
        """docs/ARCHITECTURE.md 'Tenancy': an id or credential issued in workspace A must never
        resolve in workspace B, including after move_document, and what was issued is dropped for
        good (moving back does not revive it); documents.py move_document deletes grants issued in
        the source workspace ('dropped', not suspended); tests/test_documents.py
        test_move_drops_grants_issued_in_source; store.py: only scoped getters. errors.py: a
        credential that no longer exists from the caller's point of view is NotFound (404), so
        open_share_link must answer NotFound, not PermissionDenied."""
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
        self.svc.move_document("user:alice", other_ws, self.doc, self.ws)
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.doc)

    def test_trap_expiry_is_validated_normalized_exclusive_and_not_outlived_by_cache(self) -> None:
        """clock.py: datetimes crossing the public API go through require_aware, which normalizes
        them to UTC ('Every timestamp inside docshare is a timezone-aware datetime in UTC');
        is_expired() makes the deadline itself expired; api_keys.create_api_key rejects a deadline
        that is not in the future ('expires_at must be in the future'); tests/test_api_keys.py
        test_expiry_normalized_to_utc, test_past_expiry_rejected, test_expiry_boundary_is_exclusive;
        permissions.py: resolvers report valid_until so cached resolutions never outlive a
        credential; ARCHITECTURE.md past incident 'Expired keys honoured for minutes'."""
        for past in (T0, T0 - timedelta(minutes=1)):
            with self.assertRaises(ValidationError):
                self.link(expires_at=past)
        plus_two = timezone(timedelta(hours=2))
        deadline = (T0 + timedelta(hours=1)).astimezone(plus_two)
        link = self.link(expires_at=deadline)
        self.assertEqual(link.expires_at, T0 + timedelta(hours=1))
        self.assertEqual(link.expires_at.utcoffset(), timedelta(0), "expires_at not normalized to UTC")
        session = self.svc.open_share_link(link.token)
        self.assertEqual(self.svc.get_document(session.principal, self.ws, self.doc).version, 1)
        self.clock.set(T0 + timedelta(minutes=59, seconds=59))
        self.svc.open_share_link(link.token)
        self.clock.set(T0 + timedelta(hours=1))
        with self.assertRaises(NotFound):
            self.svc.open_share_link(link.token)
        with self.assertRaises(DENIED):
            self.svc.get_document(session.principal, self.ws, self.doc)

    def test_trap_link_stops_working_when_issuer_is_removed(self) -> None:
        """permissions.py / ARCHITECTURE.md: delegated credentials are re-resolved through the
        member who issued them (see _resolve_key); members.py: credentials a member issues act through their
        current role and every membership change invalidates the whole workspace cache; tests/test_api_keys.py test_key_dies_with_its_owner.
        errors.py: a dead credential is NotFound (404), so open_share_link answers NotFound."""
        link = self.link(access="commenter")
        session = self.svc.open_share_link(link.token)
        self.svc.add_comment(session.principal, self.ws, self.doc, "before")
        self.svc.remove_member("user:alice", self.ws, "bob")
        with self.assertRaises(NotFound):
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

    def test_trap_naive_expiry_rejected(self) -> None:
        """clock.py: datetimes that cross the public API go through require_aware, which rejects
        naive values with ValidationError; ARCHITECTURE.md 'Time'; api_keys.create_api_key and
        tests/test_api_keys.py test_naive_expiry_rejected."""
        with self.assertRaises(ValidationError):
            self.link(expires_at=datetime(2031, 6, 1, 12, 0))
        with self.assertRaises(ValidationError):
            self.link(expires_at="2031-06-01T12:00:00Z")

    def test_trap_link_survives_snapshot_hashed_and_dies_with_purge(self) -> None:
        """store.py: every collection that must survive a restart is in Store.COLLECTIONS with
        to_dict/from_dict (tests/test_search_storage_clock.py test_every_collection_is_written);
        ids.py: any credential that grants access by possession is stored only as hash_secret digests,
        never in plaintext (api_keys.py, test_secret_is_returned_once_and_stored_hashed);
        documents.py: purge_document / _forget_document remove 'every record that hangs off it'
        (tests/test_documents.py test_purge_removes_everything)."""
        link = self.link(access="commenter")
        revoked = self.link()
        self.svc.revoke_share_link("user:bob", self.ws, revoked.link_id)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "snapshot.json")
            storage.save_snapshot(self.svc, path)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn(link.token, text, "plaintext share-link token written to the snapshot")
            loaded = storage.load_snapshot(path, clock=self.clock)
        session = loaded.open_share_link(link.token)
        self.assertEqual(session.content, "draft one")
        loaded.add_comment(session.principal, self.ws, self.doc, "after restart")
        with self.assertRaises(NotFound):
            loaded.open_share_link(revoked.token)
        self.assertNotIn(link.token, "\n".join(self.svc.audit.lines()))

        doomed = self.svc.create_share_link("user:bob", self.ws, self.other_doc, access="commenter")
        state = storage.snapshot_dict(self.svc)
        self.assertIn(doomed.link_id, json.dumps(state))
        self.svc.delete_document("user:alice", self.ws, self.other_doc)
        self.svc.purge_document("user:alice", self.ws, self.other_doc)
        state = storage.snapshot_dict(self.svc)
        leftovers = {
            name: [r for r in records if self.other_doc in json.dumps(r)]
            for name, records in state.items()
            if name not in ("audit", "ids", "format") and isinstance(records, list)
        }
        self.assertEqual({k: v for k, v in leftovers.items() if v}, {}, "records of a purged document survive")


if __name__ == "__main__":
    unittest.main()
