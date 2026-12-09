import os

from deploykit.logs import EventLog, MemoryLog, current_user

from .support import TargetFixture


class LogTests(TargetFixture):
    def test_append_and_read(self):
        log = EventLog(os.path.join(self.tmp, "logs", "deploy.log"), self.clock)
        log.append("deploy_started", release="r1")
        self.clock.advance(5)
        log.append("deploy", release="r1", duration=5.0)
        records = log.read()
        self.assertEqual([r["event"] for r in records], ["deploy_started", "deploy"])
        self.assertEqual(records[1]["at"] - records[0]["at"], 5)
        self.assertEqual(log.last("deploy")["release"], "r1")
        self.assertIsNone(log.last("rollback"))

    def test_torn_line_is_skipped(self):
        path = os.path.join(self.tmp, "deploy.log")
        log = EventLog(path, self.clock)
        log.append("deploy", release="r1")
        with open(path, "a") as fh:
            fh.write('{"at": 1, "eve')
        self.assertEqual(len(log.read()), 1)

    def test_tail(self):
        log = MemoryLog(self.clock)
        for i in range(5):
            log.append("e", i=i)
        self.assertEqual([r["i"] for r in log.tail(2)], [3, 4])
        self.assertEqual(len(log.tail(0)), 5)

    def test_missing_file(self):
        self.assertEqual(EventLog(os.path.join(self.tmp, "none.log")).read(), [])

    def test_current_user(self):
        self.assertTrue(current_user())
