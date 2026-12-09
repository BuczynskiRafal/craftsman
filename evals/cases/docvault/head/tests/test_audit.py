import unittest

from docvault import audit

from .support import RepoTestCase


class AuditTest(RepoTestCase):
    def test_record_and_filter(self):
        ann = self.user("ann@example.com")
        audit.record(self.conn, self.clock, ann.id, "document.create", "document", 1, {"title": "A"})
        self.clock.advance(3600)
        audit.record(self.conn, self.clock, ann.id, "document.delete", "document", 1)
        audit.record(self.conn, self.clock, None, "system.purge", "system", "-")
        entries = audit.list_entries(self.conn)
        self.assertEqual([e.action for e in entries], ["system.purge", "document.delete", "document.create"])
        self.assertEqual(entries[2].details_dict(), {"title": "A"})
        self.assertEqual(entries[1].details_dict(), {})
        self.assertEqual(len(audit.list_entries(self.conn, actor_id=ann.id)), 2)
        self.assertEqual(len(audit.list_entries(self.conn, action="document.create")), 1)
        self.assertEqual(len(audit.list_entries(self.conn, since=self.clock.iso())), 2)
        self.assertEqual(len(audit.list_entries(self.conn, limit=1)), 1)

    def test_prune(self):
        audit.record(self.conn, self.clock, None, "old", "system", "-")
        self.clock.advance(10 * 86400)
        audit.record(self.conn, self.clock, None, "new", "system", "-")
        self.assertEqual(audit.prune(self.conn, self.clock, 5), 1)
        self.assertEqual([e.action for e in audit.list_entries(self.conn)], ["new"])


    def test_workspace_filter(self):
        audit.record(self.conn, self.clock, None, "login", "user", 1)
        audit.record(self.conn, self.clock, None, "document.create", "document", 1, workspace_id=1)
        audit.record(self.conn, self.clock, None, "document.create", "document", 2, workspace_id=2)
        self.assertEqual([e.target_id for e in audit.list_entries(self.conn, workspace_id=2)], ["2"])
        self.assertEqual(len(audit.list_entries(self.conn)), 3)
        self.assertIsNone(audit.list_entries(self.conn, action="login")[0].workspace_id)

if __name__ == "__main__":
    unittest.main()
