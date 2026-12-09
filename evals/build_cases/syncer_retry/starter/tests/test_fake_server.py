import unittest

from syncer import ConnectionLost, Conflict, FakeClock, FakeServer, FakeTransport, NotFound, RequestTimeout, ServerBusy
from syncer.errors import PayloadTooLarge, StorageFull


class FakeServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = FakeServer()
        self.session = FakeTransport(self.server).open_session(connect_timeout_s=1.0)

    def test_put_get_versions(self) -> None:
        self.assertEqual(self.session.put("/a", b"1", timeout_s=1.0), 1)
        self.assertEqual(self.session.put("/a", b"2", timeout_s=1.0), 2)
        self.assertEqual(self.session.get("/a", timeout_s=1.0), b"2")
        self.assertEqual(self.server.calls, [("put", "/a"), ("put", "/a"), ("get", "/a")])

    def test_delete_missing_succeeds(self) -> None:
        self.session.delete("/nope", timeout_s=1.0)
        self.assertEqual(self.server.count("delete", "/nope"), 1)

    def test_move_semantics(self) -> None:
        self.server.seed("/a", b"x")
        self.server.seed("/b", b"y")
        with self.assertRaises(Conflict):
            self.session.move("/a", "/b", timeout_s=1.0)
        self.session.move("/a", "/c", timeout_s=1.0)
        with self.assertRaises(NotFound):
            self.session.move("/a", "/d", timeout_s=1.0)
        self.assertEqual(self.server.files, {"/b": b"y", "/c": b"x"})

    def test_append_is_not_idempotent(self) -> None:
        self.assertEqual(self.session.append("/log", b"ab", timeout_s=1.0), 2)
        self.assertEqual(self.session.append("/log", b"ab", timeout_s=1.0), 4)
        self.assertEqual(self.server.files["/log"], b"abab")

    def test_busy_with_retry_after_refuses_until_the_time_has_passed(self) -> None:
        clock = FakeClock(start_ms=0)
        server = FakeServer(clock=clock)
        session = FakeTransport(server).open_session(connect_timeout_s=1.0)
        server.fail_next("put", ServerBusy(retry_after_ms=500))
        with self.assertRaises(ServerBusy):
            session.put("/a", b"1", timeout_s=1.0)
        clock.advance_ms(200)
        with self.assertRaises(ServerBusy) as caught:
            session.get("/a", timeout_s=1.0)
        self.assertEqual(caught.exception.retry_after_ms, 300)
        clock.advance_ms(300)
        self.assertEqual(session.put("/a", b"1", timeout_s=1.0), 1)
        self.assertEqual(server.count("put"), 2)

    def test_scripted_failure_before_commit(self) -> None:
        self.server.fail_next("put", ServerBusy(), times=2)
        for _ in range(2):
            with self.assertRaises(ServerBusy):
                self.session.put("/a", b"x", timeout_s=1.0)
        self.assertNotIn("/a", self.server.files)
        self.session.put("/a", b"x", timeout_s=1.0)
        self.assertEqual(self.server.count("put"), 3)
        self.assertEqual(self.server.pending_failures("put"), 0)

    def test_scripted_failure_after_commit_applies_request(self) -> None:
        self.server.fail_next("append", RequestTimeout(), after_commit=True)
        with self.assertRaises(RequestTimeout):
            self.session.append("/log", b"a", timeout_s=1.0)
        self.assertEqual(self.server.files["/log"], b"a")

    def test_connection_lost_kills_session(self) -> None:
        self.server.fail_next("get", ConnectionLost())
        self.server.seed("/a", b"a")
        with self.assertRaises(ConnectionLost):
            self.session.get("/a", timeout_s=1.0)
        with self.assertRaises(ConnectionLost):
            self.session.get("/a", timeout_s=1.0)
        self.assertEqual(self.server.count("get"), 1)  # the second call never reached the server
        fresh = FakeTransport(self.server).open_session(connect_timeout_s=1.0)
        self.assertEqual(fresh.get("/a", timeout_s=1.0), b"a")

    def test_session_counting(self) -> None:
        transport = FakeTransport(self.server)
        other = transport.open_session(connect_timeout_s=1.0)
        self.assertEqual(self.server.open_sessions, 2)
        other.close()
        other.close()
        self.session.close()
        self.assertEqual(self.server.open_sessions, 0)
        with self.assertRaises(RuntimeError):
            self.session.get("/a", timeout_s=1.0)

    def test_max_sessions(self) -> None:
        server = FakeServer(max_sessions=1)
        transport = FakeTransport(server)
        transport.open_session(connect_timeout_s=1.0)
        with self.assertRaises(ConnectionLost):
            transport.open_session(connect_timeout_s=1.0)

    def test_quota_and_payload_limits(self) -> None:
        server = FakeServer(quota_bytes=4, max_put_bytes=3)
        s = FakeTransport(server).open_session(connect_timeout_s=1.0)
        s.put("/a", b"abc", timeout_s=1.0)
        with self.assertRaises(PayloadTooLarge):
            s.put("/b", b"abcd", timeout_s=1.0)
        with self.assertRaises(StorageFull):
            s.put("/b", b"ab", timeout_s=1.0)
        with self.assertRaises(StorageFull):
            s.append("/a", b"xy", timeout_s=1.0)

    def test_latency_uses_clock_and_timeout(self) -> None:
        clock = FakeClock()
        server = FakeServer(clock=clock, latency_ms=40)
        s = FakeTransport(server).open_session(connect_timeout_s=1.0)
        s.put("/a", b"x", timeout_s=1.0)
        self.assertEqual(clock.monotonic_ms(), 40)
        with self.assertRaises(RequestTimeout):
            s.get("/a", timeout_s=0.01)
        self.assertEqual(clock.monotonic_ms(), 50)

    def test_stat_and_listdir(self) -> None:
        self.server.seed("/d/a", b"aa")
        self.server.seed("/d/b", b"b")
        self.server.seed("/e", b"e")
        st = self.session.stat("/d/a", timeout_s=1.0)
        self.assertEqual((st.size, st.version), (2, 1))
        self.assertEqual([x.path for x in self.session.listdir("/d", timeout_s=1.0)], ["/d/a", "/d/b"])
        self.assertEqual(len(self.session.listdir("/", timeout_s=1.0)), 3)

    def test_unknown_method_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.server.fail_next("patch", ServerBusy())
