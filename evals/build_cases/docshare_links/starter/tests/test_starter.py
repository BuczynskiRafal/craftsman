"""End-to-end smoke tests for the public API."""

import unittest
from datetime import timedelta

from docshare import Conflict, NotFound, PermissionDenied, Role, ValidationError
from docshare import audit_report

from tests.support import T0, world


class StarterSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_owner_is_member(self) -> None:
        members = dict(self.svc.list_members("user:alice", self.w.ws))
        self.assertEqual(members["alice"], Role.OWNER)
        self.assertEqual(members["carol"], Role.VIEWER)

    def test_viewer_reads_document(self) -> None:
        view = self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        self.assertEqual(view.content, "ship docshare v2")
        self.assertEqual(view.version, 1)

    def test_viewer_cannot_edit(self) -> None:
        with self.assertRaises(PermissionDenied):
            self.svc.update_document("user:carol", self.w.ws, self.w.doc, "hacked")

    def test_editor_updates_create_versions(self) -> None:
        self.w.clock.advance(minutes=5)
        view = self.svc.update_document("user:bob", self.w.ws, self.w.doc, "v2 text", expected_version=1)
        self.assertEqual(view.version, 2)
        self.assertEqual(view.updated_at, T0 + timedelta(minutes=5))
        self.assertEqual(self.svc.get_version("user:carol", self.w.ws, self.w.doc, 1), "ship docshare v2")

    def test_stale_expected_version_conflicts(self) -> None:
        self.svc.update_document("user:bob", self.w.ws, self.w.doc, "v2")
        with self.assertRaises(Conflict):
            self.svc.update_document("user:bob", self.w.ws, self.w.doc, "v3", expected_version=1)

    def test_outsider_is_denied(self) -> None:
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:mallory", self.w.ws, self.w.doc)

    def test_unknown_document_is_not_found(self) -> None:
        with self.assertRaises(NotFound):
            self.svc.get_document("user:bob", self.w.ws, "doc-999")

    def test_commenter_comments_viewer_cannot(self) -> None:
        self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "looks good")
        with self.assertRaises(PermissionDenied):
            self.svc.add_comment("user:carol", self.w.ws, self.w.doc, "me too")
        comments = self.svc.list_comments("user:carol", self.w.ws, self.w.doc)
        self.assertEqual([c.body for c in comments], ["looks good"])

    def test_search_respects_permissions(self) -> None:
        self.svc.create_document("user:alice", self.w.ws, "Salaries", "docshare budget", restricted=True)
        titles = [d.title for d in self.svc.search("user:carol", self.w.ws, "docshare")]
        self.assertEqual(titles, ["Roadmap"])
        titles = sorted(d.title for d in self.svc.search("user:alice", self.w.ws, "docshare"))
        self.assertEqual(titles, ["Roadmap", "Salaries"])

    def test_trashed_document_is_not_found(self) -> None:
        self.svc.delete_document("user:alice", self.w.ws, self.w.doc)
        with self.assertRaises(NotFound):
            self.svc.get_document("user:bob", self.w.ws, self.w.doc)
        self.svc.restore_document("user:alice", self.w.ws, self.w.doc)
        self.assertEqual(self.svc.get_document("user:bob", self.w.ws, self.w.doc).version, 1)

    def test_bad_role_is_validation_error(self) -> None:
        with self.assertRaises(ValidationError):
            self.svc.add_member("user:alice", self.w.ws, "erin", "superuser")

    def test_audit_timeline_lists_document_activity(self) -> None:
        self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        timeline = audit_report.document_timeline(self.svc.audit.lines(), self.w.ws, self.w.doc)
        self.assertEqual([e.action for e in timeline], ["document.created", "document.viewed"])
        self.assertEqual(timeline[1].actor, "user:carol")
        self.assertEqual(timeline[1].ts, T0)

    def test_api_key_round_trip(self) -> None:
        issued = self.svc.create_api_key("user:bob", self.w.ws, scope="viewer")
        principal = self.svc.authenticate_api_key(issued.secret)
        self.assertEqual(self.svc.get_document(principal, self.w.ws, self.w.doc).title, "Roadmap")
        self.svc.revoke_api_key("user:bob", self.w.ws, issued.key_id)
        with self.assertRaises(NotFound):
            self.svc.authenticate_api_key(issued.secret)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document(principal, self.w.ws, self.w.doc)


if __name__ == "__main__":
    unittest.main()
