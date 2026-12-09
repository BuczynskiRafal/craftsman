import unittest
from datetime import timedelta

from authsvc import audit
from tests.helpers import make_service


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.log = self.svc.audit

    def test_record_and_query(self):
        self.log.record(audit.LOGIN_OK, actor_id=1, subject_id=1, ip="1.2.3.4", session_id=7)
        self.svc.clock.advance(minutes=1)
        self.log.record(audit.LOGIN_FAILED, subject_id=2, ip="5.6.7.8", reason="bad password")
        entries = self.log.query()
        self.assertEqual([e.event for e in entries], [audit.LOGIN_FAILED, audit.LOGIN_OK])
        self.assertEqual(entries[1].detail, {"session_id": 7})
        self.assertEqual([e.subject_id for e in self.log.query(event=audit.LOGIN_FAILED)], [2])
        self.assertEqual(len(self.log.query(since=self.svc.clock.now())), 1)
        self.assertEqual(len(self.log.query(actor_id=1)), 1)

    def test_prune(self):
        self.log.record(audit.LOGOUT)
        self.svc.clock.advance(days=2)
        self.log.record(audit.LOGOUT)
        self.assertEqual(self.log.prune(self.svc.clock.now() - timedelta(days=1)), 1)


if __name__ == "__main__":
    unittest.main()
