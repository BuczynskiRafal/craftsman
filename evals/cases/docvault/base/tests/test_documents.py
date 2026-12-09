import unittest

from docvault import documents, versions
from docvault.errors import Conflict, NotFound

from .support import RepoTestCase


class DocumentsTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")

    def create(self, title, body="", **kwargs):
        return documents.create_document(self.conn, self.clock, self.ann.id, title, body, **kwargs)

    def test_create_sets_version_slug_and_first_revision(self):
        doc = self.create("Quarterly Plan", "draft")
        self.assertEqual((doc.version, doc.slug, doc.visibility), (1, "quarterly-plan", "private"))
        revs = versions.list_revisions(self.conn, doc.id)
        self.assertEqual([(r.version, r.body) for r in revs], [(1, "draft")])

    def test_slugs_are_unique(self):
        first = self.create("Plan")
        second = self.create("plan!")
        third = self.create("PLAN")
        self.assertEqual([first.slug, second.slug, third.slug], ["plan", "plan-2", "plan-3"])

    def test_find_by_slug(self):
        doc = self.create("Release Notes")
        self.assertEqual(documents.find_by_slug(self.conn, "Release-Notes").id, doc.id)
        with self.assertRaises(NotFound):
            documents.find_by_slug(self.conn, "nothing-here")

    def test_update_bumps_version_and_records_revision(self):
        doc = self.create("Plan", "v1")
        self.clock.advance(60)
        updated = documents.update_document(self.conn, self.clock, doc.id, self.ann.id, expected_version=1, body="v2")
        self.assertEqual(updated.version, 2)
        self.assertNotEqual(updated.updated_at, doc.updated_at)
        self.assertEqual(versions.get_revision(self.conn, doc.id, 2).body, "v2")
        self.assertEqual(versions.get_revision(self.conn, doc.id, 1).body, "v1")

    def test_visibility_change_keeps_version(self):
        doc = self.create("Plan")
        updated = documents.update_document(
            self.conn, self.clock, doc.id, self.ann.id, expected_version=1, visibility="shared"
        )
        self.assertEqual((updated.version, updated.visibility), (1, "shared"))
        self.assertEqual(len(versions.list_revisions(self.conn, doc.id)), 1)

    def test_retitle_changes_slug(self):
        doc = self.create("Plan")
        self.create("Roadmap")
        updated = documents.update_document(
            self.conn, self.clock, doc.id, self.ann.id, expected_version=1, title="Roadmap"
        )
        self.assertEqual(updated.slug, "roadmap-2")

    def test_stale_version_conflicts(self):
        doc = self.create("Plan")
        documents.update_document(self.conn, self.clock, doc.id, self.ann.id, expected_version=1, body="a")
        with self.assertRaises(Conflict) as caught:
            documents.update_document(self.conn, self.clock, doc.id, self.ann.id, expected_version=1, body="b")
        self.assertEqual(caught.exception.details["current_version"], 2)
        self.assertEqual(documents.get_document(self.conn, doc.id).body, "a")

    def test_delete_restore(self):
        doc = self.create("Plan")
        documents.delete_document(self.conn, self.clock, doc.id)
        with self.assertRaises(NotFound):
            documents.get_document(self.conn, doc.id)
        self.assertIsNotNone(documents.get_document(self.conn, doc.id, include_deleted=True).deleted_at)
        restored = documents.restore_document(self.conn, self.clock, doc.id)
        self.assertIsNone(restored.deleted_at)
        self.assertEqual(documents.restore_document(self.conn, self.clock, doc.id), restored)

    def test_list_and_count(self):
        bob = self.user("bob@example.com")
        a = self.create("A")
        documents.create_document(self.conn, self.clock, bob.id, "B")
        c = self.create("C")
        documents.delete_document(self.conn, self.clock, c.id)
        self.assertEqual([d.title for d in documents.list_documents(self.conn)], ["A", "B"])
        self.assertEqual([d.id for d in documents.list_documents(self.conn, owner_id=self.ann.id)], [a.id])
        self.assertEqual(len(documents.list_documents(self.conn, include_deleted=True)), 3)
        self.assertEqual([d.title for d in documents.list_documents(self.conn, limit=1, offset=1)], ["B"])
        self.assertEqual(documents.count_documents(self.conn), 2)
        self.assertEqual(documents.count_documents(self.conn, owner_id=bob.id), 1)
        self.assertEqual([d.title for d in documents.iter_documents(self.conn)], ["A", "B"])

    def test_purge_deleted(self):
        old = self.create("Old")
        documents.delete_document(self.conn, self.clock, old.id)
        self.clock.advance(31 * 86400)
        recent = self.create("Recent")
        documents.delete_document(self.conn, self.clock, recent.id)
        self.assertEqual(documents.purge_deleted(self.conn, self.clock, 30), [old.id])
        self.assertEqual(versions.list_revisions(self.conn, old.id), [])
        self.assertIsNotNone(documents.get_document(self.conn, recent.id, include_deleted=True))


class DiffStatsTest(unittest.TestCase):
    def test_diff_stats(self):
        self.assertEqual(versions.diff_stats("a\nb\nc", "a\nc\nd\ne"), {"added": 2, "removed": 1})


if __name__ == "__main__":
    unittest.main()
