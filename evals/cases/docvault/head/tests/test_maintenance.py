import contextlib
import io
import json
import os
import unittest

from docvault import attachments, audit, documents, maintenance
from docvault.config import Config

from .support import AppTestCase


class MaintenanceTest(AppTestCase):
    def test_run_all(self):
        ann = self.make_user("ann@example.com")
        doc = documents.create_document(self.conn, self.clock, 1, ann.id, "Old")
        attachments.add_attachment(self.conn, self.app.store, self.clock, 1, doc.id, ann.id, "a.txt", b"a")
        documents.delete_document(self.conn, self.clock, 1, doc.id)
        audit.record(self.conn, self.clock, ann.id, "x", "y", 1)
        self.app.store.put(b"orphan")
        self.clock.advance(400 * 86400)
        result = maintenance.run_all(self.app)
        self.assertEqual(result["documents_purged"], 1)
        self.assertEqual(result["audit_pruned"], 1)
        self.assertEqual(result["blobs_removed"], 2)

    def test_main_reads_config(self):
        path = os.path.join(self.root, "config.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"storage_root": os.path.join(self.root, "b2"), "export_root": os.path.join(self.root, "e2")}, handle)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(maintenance.main([]), 2)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(maintenance.main([path]), 0)
        self.assertEqual(json.loads(out.getvalue())["documents_purged"], 0)
        with self.assertRaises(ValueError):
            Config.from_mapping({"storage_root": "x", "export_root": "y", "colour": "blue"})


if __name__ == "__main__":
    unittest.main()
