import unittest

from authsvc.errors import Conflict, NotFound, ValidationError
from tests.helpers import add_user, make_service


class UsersTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()

    def test_create_and_find(self):
        user = add_user(self.svc, "Alice")
        self.assertEqual(user.username, "alice")
        self.assertEqual(self.svc.users.find_by_username(" ALICE ").id, user.id)
        self.assertEqual(self.svc.users.find_by_email("Alice@EXAMPLE.com").id, user.id)
        self.assertNotIn("password_hash", user.public())

    def test_duplicate(self):
        add_user(self.svc, "alice")
        with self.assertRaises(Conflict):
            self.svc.users.create("alice", "other@example.com", "x")

    def test_missing(self):
        with self.assertRaises(NotFound):
            self.svc.users.get(99)
        with self.assertRaises(NotFound):
            self.svc.users.set_disabled(99, True)

    def test_set_password_hash_tracks_change_time(self):
        user = add_user(self.svc, "alice")
        self.svc.clock.advance(days=1)
        self.svc.users.set_password_hash(user.id, "pbkdf2$2$1$AA$AA", changed=False)
        self.assertEqual(self.svc.users.get(user.id).password_changed_at, user.password_changed_at)
        self.svc.users.set_password_hash(user.id, "pbkdf2$2$1$AA$BB")
        self.assertGreater(self.svc.users.get(user.id).password_changed_at, user.password_changed_at)

    def test_search_sort_and_page(self):
        for name in ("carol", "alice", "bob", "dave"):
            add_user(self.svc, name)
            self.svc.clock.advance(minutes=1)
        page = self.svc.users.search(sort="-created", limit=2)
        self.assertEqual([u.username for u in page.items], ["dave", "bob"])
        self.assertEqual(page.total, 4)
        self.assertTrue(page.has_more)
        self.assertEqual([u.username for u in self.svc.users.search("ar").items], ["carol"])

    def test_search_escapes_like(self):
        add_user(self.svc, "a_b")
        add_user(self.svc, "axb")
        self.assertEqual([u.username for u in self.svc.users.search("a_").items], ["a_b"])

    def test_search_rejects_unknown_sort(self):
        with self.assertRaises(ValidationError):
            self.svc.users.search(sort="password_hash")


if __name__ == "__main__":
    unittest.main()
