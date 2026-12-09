import os
import unittest

from docvault import attachments, documents, quota
from docvault.errors import NotFound, QuotaExceeded
from docvault.storage import BlobStore

from .support import RepoTestCase


class AttachmentsTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.store = BlobStore(os.path.join(self._tmp.name, "blobs"))
        self.ann = self.user("ann@example.com")
        self.doc = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "Plan")

    def tearDown(self):
        super().tearDown()
        self._tmp.cleanup()

    def add(self, name, data, uploader=None, document=None):
        return attachments.add_attachment(
            self.conn, self.store, self.clock, self.ws_id, (document or self.doc).id, (uploader or self.ann).id,
            name, data,
        )

    def test_add_get_list(self):
        first = self.add("a.txt", b"aaa")
        second = self.add("b.txt", b"bb")
        self.assertEqual(attachments.get_attachment(self.conn, self.ws_id, first.id).size, 3)
        self.assertEqual([a.id for a in attachments.list_for_document(self.conn, self.ws_id, self.doc.id)], [first.id, second.id])
        self.assertEqual(attachments.read_data(self.store, second), b"bb")

    def test_delete_hides_attachment(self):
        item = self.add("a.txt", b"aaa")
        attachments.delete_attachment(self.conn, self.clock, self.ws_id, item.id)
        with self.assertRaises(NotFound):
            attachments.get_attachment(self.conn, self.ws_id, item.id)
        self.assertEqual(attachments.list_for_document(self.conn, self.ws_id, self.doc.id), [])

    def test_total_bytes_counts_live_uploads_of_the_workspace(self):
        bob = self.user("bob@example.com")
        self.add("a.txt", b"12345")
        gone = self.add("b.txt", b"123")
        self.add("c.txt", b"1234567", uploader=bob)
        attachments.delete_attachment(self.conn, self.clock, self.ws_id, gone.id)
        self.assertEqual(attachments.total_bytes(self.conn, self.ws_id), 12)
        self.assertEqual(attachments.total_bytes(self.conn, self.ws_id, uploader_id=self.ann.id), 5)
        self.assertEqual(attachments.total_bytes(self.conn, self.ws_id, uploader_id=bob.id), 7)

    def test_attachments_of_another_workspace_are_not_found(self):
        other = self.workspace("acme", self.ann)
        elsewhere = documents.create_document(self.conn, self.clock, other.id, self.ann.id, "Elsewhere")
        item = attachments.add_attachment(
            self.conn, self.store, self.clock, other.id, elsewhere.id, self.ann.id, "x.txt", b"xx"
        )
        with self.assertRaises(NotFound):
            attachments.get_attachment(self.conn, self.ws_id, item.id)
        with self.assertRaises(NotFound):
            attachments.delete_attachment(self.conn, self.clock, self.ws_id, item.id)
        self.assertEqual(attachments.list_for_document(self.conn, self.ws_id, elsewhere.id), [])
        self.assertEqual(attachments.total_bytes(self.conn, other.id), 2)

    def test_garbage_collection(self):
        keep = self.add("a.txt", b"keep")
        stray = self.store.put(b"stray")
        self.assertEqual(attachments.collect_garbage(self.conn, self.store), [stray])
        self.assertTrue(self.store.exists(keep.blob_key))


class QuotaTest(AttachmentsTest):
    def test_quota(self):
        self.add("a.txt", b"x" * 60)
        self.assertEqual(quota.check_user_quota(self.conn, self.ann, 40, 100), 60)
        with self.assertRaises(QuotaExceeded) as caught:
            quota.check_user_quota(self.conn, self.ann, 41, 100)
        self.assertEqual(caught.exception.details["used"], 60)
        self.assertEqual(quota.check_user_quota(self.conn, self.ann, 10_000, None), 60)

    def test_usage(self):
        self.add("a.txt", b"x" * 30)
        self.assertEqual(quota.usage(self.conn, self.ann, 100), {"used": 30, "limit": 100, "remaining": 70})
        self.assertEqual(quota.usage(self.conn, self.ann, None)["remaining"], None)


if __name__ == "__main__":
    unittest.main()
