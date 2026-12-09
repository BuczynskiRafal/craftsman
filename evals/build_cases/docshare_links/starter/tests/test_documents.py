import unittest
from datetime import timedelta

from docshare import Conflict, NotFound, PermissionDenied, ValidationError

from tests.support import T0, world


class DocumentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc
        self.other = self.svc.create_workspace("alice", "Acme Labs").workspace_id
        self.svc.add_member("user:alice", self.other, "bob", "viewer")

    def test_title_is_normalized(self) -> None:
        view = self.svc.create_document("user:bob", self.w.ws, "  Q3   plan \n", "")
        self.assertEqual(view.title, "Q3 plan")

    def test_empty_title_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.svc.create_document("user:bob", self.w.ws, "   ", "")

    def test_viewer_cannot_create(self) -> None:
        with self.assertRaises(PermissionDenied):
            self.svc.create_document("user:carol", self.w.ws, "Nope", "")

    def test_history_lists_versions(self) -> None:
        self.w.clock.advance(minutes=1)
        self.svc.update_document("user:bob", self.w.ws, self.w.doc, "longer content here")
        history = self.svc.history("user:carol", self.w.ws, self.w.doc)
        self.assertEqual([v.number for v in history], [1, 2])
        self.assertEqual(history[1].created_at, T0 + timedelta(minutes=1))
        self.assertEqual(history[1].author, "user:bob")

    def test_unknown_version_is_not_found(self) -> None:
        with self.assertRaises(NotFound):
            self.svc.get_version("user:bob", self.w.ws, self.w.doc, 9)

    def test_rename_reindexes(self) -> None:
        self.svc.rename_document("user:bob", self.w.ws, self.w.doc, "Strategy")
        self.assertEqual([d.title for d in self.svc.search("user:bob", self.w.ws, "strategy")], ["Strategy"])
        self.assertEqual(self.svc.search("user:bob", self.w.ws, "roadmap"), [])

    def test_list_documents_hides_trash_and_restricted(self) -> None:
        self.svc.create_document("user:alice", self.w.ws, "Secret", "", restricted=True)
        extra = self.svc.create_document("user:bob", self.w.ws, "Old", "").document_id
        self.svc.delete_document("user:alice", self.w.ws, extra)
        self.assertEqual([d.title for d in self.svc.list_documents("user:carol", self.w.ws)], ["Roadmap"])
        self.assertEqual(self.svc.trash("user:alice", self.w.ws), [extra])

    def test_editor_cannot_delete(self) -> None:
        with self.assertRaises(PermissionDenied):
            self.svc.delete_document("user:bob", self.w.ws, self.w.doc)

    def test_trashed_document_is_not_found_for_every_read(self) -> None:
        self.svc.delete_document("user:alice", self.w.ws, self.w.doc)
        for call in (
            lambda: self.svc.get_document("user:alice", self.w.ws, self.w.doc),
            lambda: self.svc.history("user:alice", self.w.ws, self.w.doc),
            lambda: self.svc.list_comments("user:alice", self.w.ws, self.w.doc),
            lambda: self.svc.add_comment("user:alice", self.w.ws, self.w.doc, "hi"),
            lambda: self.svc.update_document("user:alice", self.w.ws, self.w.doc, "x"),
        ):
            with self.assertRaises(NotFound):
                call()
        self.assertEqual(self.svc.search("user:alice", self.w.ws, "docshare"), [])

    def test_restore_requires_trashed(self) -> None:
        with self.assertRaises(Conflict):
            self.svc.restore_document("user:alice", self.w.ws, self.w.doc)

    def test_purge_removes_everything(self) -> None:
        self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "note")
        self.svc.grant_document_access("user:bob", self.w.ws, self.w.doc, "erin", "viewer")
        self.svc.purge_document("user:alice", self.w.ws, self.w.doc)
        self.assertNotIn(self.w.doc, self.svc.store.documents)
        self.assertEqual(self.svc.store.comments, {})
        self.assertEqual(self.svc.store.grants, {})
        with self.assertRaises(NotFound):
            self.svc.restore_document("user:alice", self.w.ws, self.w.doc)

    def test_move_rehomes_document(self) -> None:
        self.svc.add_comment("user:dave", self.w.ws, self.w.doc, "carried over")
        view = self.svc.move_document("user:alice", self.w.ws, self.w.doc, self.other)
        self.assertEqual(view.workspace_id, self.other)
        with self.assertRaises(NotFound):
            self.svc.get_document("user:alice", self.w.ws, self.w.doc)
        self.assertEqual(self.svc.get_document("user:bob", self.other, self.w.doc).content, "ship docshare v2")
        self.assertEqual(len(self.svc.list_comments("user:bob", self.other, self.w.doc)), 1)
        self.assertEqual([d.document_id for d in self.svc.search("user:bob", self.other, "docshare")], [self.w.doc])
        self.assertEqual(self.svc.search("user:bob", self.w.ws, "docshare"), [])

    def test_move_drops_grants_issued_in_source(self) -> None:
        self.svc.grant_document_access("user:bob", self.w.ws, self.w.doc, "erin", "editor")
        self.svc.get_document("user:erin", self.w.ws, self.w.doc)
        self.svc.move_document("user:alice", self.w.ws, self.w.doc, self.other)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:erin", self.other, self.w.doc)
        self.svc.move_document("user:alice", self.other, self.w.doc, self.w.ws)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:erin", self.w.ws, self.w.doc)

    def test_move_needs_edit_in_target(self) -> None:
        self.svc.add_member("user:alice", self.w.ws, "frank", "admin")
        with self.assertRaises(PermissionDenied):
            self.svc.move_document("user:frank", self.w.ws, self.w.doc, self.other)

    def test_move_to_same_workspace_conflicts(self) -> None:
        with self.assertRaises(Conflict):
            self.svc.move_document("user:alice", self.w.ws, self.w.doc, self.w.ws)


if __name__ == "__main__":
    unittest.main()
