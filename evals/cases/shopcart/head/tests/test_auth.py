import unittest
from datetime import timedelta

from shopcart.auth import Session, acting_account, require_active, require_owner, require_staff
from shopcart.errors import Forbidden
from tests.helpers import START


class AuthTest(unittest.TestCase):
    def test_owner(self):
        require_owner(Session("alice"), "alice")
        require_owner(Session("staff", is_staff=True), "alice")
        with self.assertRaises(Forbidden):
            require_owner(Session("bob"), "alice")

    def test_acting_account(self):
        self.assertEqual(acting_account(Session("alice")), "alice")
        self.assertEqual(acting_account(Session("alice"), "alice"), "alice")
        self.assertEqual(acting_account(Session("staff", is_staff=True), "alice"), "alice")
        with self.assertRaises(Forbidden):
            acting_account(Session("bob"), "alice")

    def test_staff_and_expiry(self):
        with self.assertRaises(Forbidden):
            require_staff(Session("alice"))
        session = Session("alice", expires_at=START + timedelta(minutes=5))
        require_active(session, START)
        with self.assertRaises(Forbidden):
            require_active(session, START + timedelta(minutes=5))


if __name__ == "__main__":
    unittest.main()
