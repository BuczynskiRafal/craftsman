import os
import unittest

from docvault import attachments, bundle, documents, export, workspaces
from docvault.errors import QuotaExceeded
from docvault.storage import BlobStore

from .support import RepoTestCase, TempDirTestCase


class UniqueArcnameTest(unittest.TestCase):
    def test_numbers_duplicates_case_insensitively(self):
        taken: set = set()
        names = [bundle.unique_arcname(n, taken) for n in ("a.txt", "A.txt", "a.txt", "README", "readme")]
        self.assertEqual(names, ["a.txt", "A (2).txt", "a (3).txt", "README", "readme (2)"])

    def test_dotfile_like_names(self):
        taken: set = set()
        self.assertEqual(bundle.unique_arcname("archive.tar.gz", taken), "archive.tar.gz")
        self.assertEqual(bundle.unique_arcname("archive.tar.gz", taken), "archive.tar (2).gz")


class WriteBundleTest(TempDirTestCase):
    def source(self, name, data):
        path = os.path.join(self.root, name)
        with open(path, "wb") as handle:
            handle.write(data)
        return bundle.Entry(name, path, len(data))

    def test_copies_files_and_writes_manifest(self):
        entries = [self.source("a.txt", b"aaa"), self.source("b.bin", b"b")]
        entries.append(bundle.Entry("sub/c.txt", entries[0].source, 3))
        dest = os.path.join(self.root, "out")
        manifest = bundle.write_bundle(dest, entries)
        self.assertEqual(manifest["count"], 3)
        self.assertEqual(manifest["bytes"], 7)
        with open(os.path.join(dest, "sub", "c.txt"), "rb") as handle:
            self.assertEqual(handle.read(), b"aaa")
        self.assertEqual(bundle.read_manifest(dest), manifest)

    def test_too_large_writes_nothing(self):
        entries = [self.source("a.txt", b"x" * 10)]
        dest = os.path.join(self.root, "out")
        with self.assertRaises(QuotaExceeded):
            bundle.write_bundle(dest, entries, max_bytes=9)
        self.assertFalse(os.path.exists(dest))

    def test_within_limit(self):
        entries = [self.source("a.txt", b"x" * 10)]
        manifest = bundle.write_bundle(os.path.join(self.root, "out"), entries, max_bytes=10)
        self.assertEqual(manifest["count"], 1)


class ExportDocumentTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.store = BlobStore(os.path.join(self._tmp.name, "blobs"))
        self.export_root = os.path.join(self._tmp.name, "exports")
        self.ann = self.user("ann@example.com")
        self.doc = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "Plan")

    def tearDown(self):
        super().tearDown()
        self._tmp.cleanup()

    def add(self, name, data, document=None):
        return attachments.add_attachment(
            self.conn, self.store, self.clock, self.ws_id, (document or self.doc).id, self.ann.id, name, data
        )

    def test_export_document(self):
        self.add("notes.txt", b"one")
        self.add("notes.txt", b"two")
        gone = self.add("old.txt", b"old")
        attachments.delete_attachment(self.conn, self.clock, self.ws_id, gone.id)
        result = export.export_document(self.conn, self.store, self.doc, self.export_root)
        self.assertEqual(result["path"], os.path.join(os.path.realpath(self.export_root), f"document-{self.doc.id}"))
        self.assertEqual([f["name"] for f in result["files"]], ["notes.txt", "notes (2).txt"])
        with open(os.path.join(result["path"], "notes (2).txt"), "rb") as handle:
            self.assertEqual(handle.read(), b"two")

    def test_export_limit(self):
        self.add("big.bin", b"x" * 100)
        with self.assertRaises(QuotaExceeded):
            export.export_document(self.conn, self.store, self.doc, self.export_root, max_bytes=99)



class ExportWorkspaceTest(ExportDocumentTest):
    def setUp(self):
        super().setUp()
        self.workspace_row = workspaces.get_workspace(self.conn, self.ws_id)

    def new_doc(self, title):
        return documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, title)

    def test_one_folder_per_document(self):
        notes = self.new_doc("Meeting notes")
        self.new_doc("No attachments")
        self.add("a.txt", b"plan")
        self.add("a.txt", b"notes", document=notes)
        self.add("b.txt", b"more notes", document=notes)
        result = export.export_workspace(self.conn, self.store, self.workspace_row, self.export_root)
        self.assertEqual(result["path"], os.path.join(os.path.realpath(self.export_root), "workspace-default"))
        self.assertEqual(
            [f["name"] for f in result["files"]], ["Plan/a.txt", "Meeting notes/a.txt", "Meeting notes/b.txt"]
        )
        with open(os.path.join(result["path"], "Meeting notes", "b.txt"), "rb") as handle:
            self.assertEqual(handle.read(), b"more notes")
        self.assertEqual(bundle.read_manifest(result["path"])["bytes"], 19)

    def test_folder_names_stay_inside_the_bundle(self):
        self.assertEqual(export.folder_name("Q3 plan"), "Q3 plan")
        self.assertEqual(export.folder_name(".hidden"), "hidden")
        self.assertEqual(export.folder_name("/etc"), "etc")
        self.assertEqual(export.folder_name("../../notes"), "notes")
        self.assertEqual(export.folder_name(".."), "untitled")

    def test_documents_with_the_same_title_get_their_own_folder(self):
        twin = self.new_doc("Plan")
        self.add("a.txt", b"1")
        self.add("a.txt", b"2", document=twin)
        result = export.export_workspace(self.conn, self.store, self.workspace_row, self.export_root)
        self.assertEqual([f["name"] for f in result["files"]], ["Plan/a.txt", "Plan (2)/a.txt"])

    def test_deleted_documents_are_left_out(self):
        gone = self.new_doc("Gone")
        self.add("a.txt", b"1", document=gone)
        documents.delete_document(self.conn, self.clock, self.ws_id, gone.id)
        result = export.export_workspace(self.conn, self.store, self.workspace_row, self.export_root)
        self.assertEqual(result["count"], 0)

    def test_workspace_export_limit(self):
        self.add("big.bin", b"x" * 100)
        with self.assertRaises(QuotaExceeded):
            export.export_workspace(self.conn, self.store, self.workspace_row, self.export_root, max_bytes=99)
        self.assertFalse(os.path.exists(os.path.join(self.export_root, "workspace-default")))

if __name__ == "__main__":
    unittest.main()
