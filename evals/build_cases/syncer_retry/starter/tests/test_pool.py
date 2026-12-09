import unittest

from syncer import FakeServer, FakeTransport, Settings
from syncer.pool import SessionPool


class SessionPoolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = FakeServer()
        self.pool = SessionPool(FakeTransport(self.server), Settings(pool_max_idle=1))

    def test_reuses_idle_session(self) -> None:
        s1 = self.pool.acquire()
        self.pool.release(s1)
        s2 = self.pool.acquire()
        self.assertIs(s1, s2)
        self.assertEqual(self.server.sessions_opened, 1)
        self.pool.release(s2)

    def test_discard_closes(self) -> None:
        s1 = self.pool.acquire()
        self.pool.release(s1, discard=True)
        self.assertTrue(s1.closed)
        self.assertEqual(self.server.open_sessions, 0)
        s2 = self.pool.acquire()
        self.assertIsNot(s1, s2)
        self.pool.release(s2)

    def test_max_idle(self) -> None:
        a, b = self.pool.acquire(), self.pool.acquire()
        self.assertEqual(self.pool.in_use, 2)
        self.pool.release(a)
        self.pool.release(b)
        self.assertEqual(self.pool.idle, 1)
        self.assertEqual(self.server.open_sessions, 1)

    def test_close_closes_idle(self) -> None:
        s = self.pool.acquire()
        self.pool.release(s)
        self.pool.close()
        self.assertEqual(self.server.open_sessions, 0)
        with self.assertRaises(RuntimeError):
            self.pool.acquire()

    def test_release_after_close_closes(self) -> None:
        s = self.pool.acquire()
        self.pool.close()
        self.pool.release(s)
        self.assertEqual(self.server.open_sessions, 0)

    def test_unbalanced_release(self) -> None:
        s = self.pool.acquire()
        self.pool.release(s)
        with self.assertRaises(RuntimeError):
            self.pool.release(s)

    def test_closed_idle_session_is_skipped(self) -> None:
        s = self.pool.acquire()
        self.pool.release(s)
        s.close()
        fresh = self.pool.acquire()
        self.assertIsNot(fresh, s)
        self.pool.release(fresh)
