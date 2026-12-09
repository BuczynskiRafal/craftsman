import unittest
from datetime import timedelta

from shopcart.auth import Session, acting_user, require_active, require_owner, require_staff
from shopcart.errors import Forbidden
from tests.helpers import START


class AuthTest(unittest.TestCase):
    def test_owner(self):
        require_owner(Session("alice"), "alice")
        require_owner(Session("staff", is_staff=True), "alice")
        with self.assertRaises(Forbidden):
            require_owner(Session("bob"), "alice")

    def test_acting_user(self):
        self.assertEqual(acting_user(Session("alice")), "alice")
        self.assertEqual(acting_user(Session("alice"), "alice"), "alice")
        self.assertEqual(acting_user(Session("staff", is_staff=True), "alice"), "alice")
        with self.assertRaises(Forbidden):
            acting_user(Session("bob"), "alice")

    def test_staff_and_expiry(self):
        with self.assertRaises(Forbidden):
            require_staff(Session("alice"))
        session = Session("alice", expires_at=START + timedelta(minutes=5))
        require_active(session, START)
        with self.assertRaises(Forbidden):
            require_active(session, START + timedelta(minutes=5))


if __name__ == "__main__":
    unittest.main()
