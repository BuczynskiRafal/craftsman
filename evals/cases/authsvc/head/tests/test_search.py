import unittest
from datetime import timedelta

from authsvc import search
from authsvc.errors import ValidationError
from authsvc.search import SessionQuery, search_sessions
from tests.helpers import PASSWORD, add_user, make_service


class SessionSearchTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.alice = add_user(self.svc, "alice")
        self.bob = add_user(self.svc, "bob")
        self.ids = {}
        for name, user, ip in (("a1", "alice", "10.0.0.1"), ("b1", "bob", "10.0.1.7"),
                               ("a2", "alice", "192.168.1.5"), ("b2", "bob", "10.0.0.20")):
            _, session = self.svc.login(user, PASSWORD, ip=ip)
            self.ids[name] = session.id
            self.svc.clock.advance(minutes=10)

    def find(self, **filters):
        page = search_sessions(self.svc.db, self.svc.clock, SessionQuery(**filters))
        return [row.id for row in page.items], page

    def names(self, ids):
        by_id = {v: k for k, v in self.ids.items()}
        return [by_id[i] for i in ids]

    def test_default_is_newest_first(self):
        ids, page = self.find()
        self.assertEqual(self.names(ids), ["b2", "a2", "b1", "a1"])
        self.assertEqual(page.total, 4)

    def test_filter_by_user(self):
        ids, _ = self.find(user="Alice")
        self.assertEqual(self.names(ids), ["a2", "a1"])

    def test_filter_by_ip_prefix(self):
        ids, _ = self.find(ip_prefix="10.0.0.", sort="ip:asc")
        self.assertEqual(self.names(ids), ["a1", "b2"])

    def test_ip_prefix_is_literal(self):
        ids, _ = self.find(ip_prefix="10_0")
        self.assertEqual(ids, [])

    def test_created_since(self):
        since = self.svc.clock.now() - timedelta(minutes=20)
        ids, _ = self.find(created_since=since)
        self.assertEqual(self.names(ids), ["b2", "a2"])

    def test_active_filter(self):
        self.svc.sessions.revoke(self.ids["b1"])
        ids, page = self.find(active=True, sort="created:asc")
        self.assertEqual(self.names(ids), ["a1", "a2", "b2"])
        self.assertTrue(all(row.active for row in page.items))

    def test_sort_by_user_then_newest(self):
        ids, _ = self.find(sort="user:asc")
        self.assertEqual(self.names(ids), ["a2", "a1", "b2", "b1"])

    def test_sort_key_must_be_known(self):
        with self.assertRaises(ValidationError):
            self.find(sort="token_hash:asc")
        with self.assertRaises(ValidationError):
            search.order_clause("password_hash")

    def test_sort_direction_must_be_known(self):
        self.assertEqual(search.order_clause("ip:DESC"), "ORDER BY s.ip desc, s.id DESC")
        self.assertEqual(search.order_clause("user"), "ORDER BY u.username asc, s.id DESC")
        with self.assertRaises(ValidationError):
            self.find(sort="created:sideways")
        with self.assertRaises(ValidationError):
            search.order_clause("created:1; DROP TABLE sessions")

    def test_paging(self):
        ids, page = self.find(limit=3, offset=1)
        self.assertEqual(self.names(ids), ["a2", "b1", "a1"])
        self.assertFalse(page.has_more)

    def test_row_public(self):
        _, page = self.find(user="bob", limit=1)
        public = page.items[0].public()
        self.assertEqual(public["username"], "bob")
        self.assertTrue(public["active"])
        self.assertNotIn("token_hash", public)


if __name__ == "__main__":
    unittest.main()
