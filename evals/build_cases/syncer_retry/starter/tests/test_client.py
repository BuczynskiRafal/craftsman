import os
import tempfile
import unittest

from syncer import (
    Append,
    ConnectionLost,
    Download,
    NotFound,
    OpLog,
    RequestTimeout,
    Settings,
    StorageFull,
    SyncError,
    Upload,
    ValidationError,
)

from tests.support import world


class SyncClientTests(unittest.TestCase):
    def test_sync_ids_are_sequential(self) -> None:
        w = world()
        first = w.client.sync([Upload("/a", b"a")])
        second = w.client.sync([Download("/a")])
        self.assertEqual((first.sync_id, second.sync_id), ("sync-000001", "sync-000002"))

    def test_one_session_per_sync(self) -> None:
        w = world()
        w.client.sync([Upload("/a", b"a"), Upload("/b", b"b"), Download("/a")])
        self.assertEqual(w.server.sessions_opened, 1)
        self.assertEqual(w.server.open_sessions, 1)  # idle in the pool
        w.client.close()
        self.assertEqual(w.server.open_sessions, 0)

    def test_sync_stops_at_first_failure(self) -> None:
        w = world()
        with self.assertRaises(NotFound):
            w.client.sync([Upload("/a", b"a"), Download("/missing"), Upload("/b", b"b")])
        self.assertNotIn("/b", w.server.files)
        self.assertEqual([r.status for r in w.client.oplog.records], ["ok", "error"])

    def test_request_timeout_is_passed_in_seconds(self) -> None:
        w = world(settings=Settings(request_timeout_ms=30), latency_ms=50)
        with self.assertRaises(RequestTimeout):
            w.client.upload("/a", b"a")
        self.assertEqual(w.clock.monotonic_ms(), 1_030)

    def test_pacing_between_operations_uses_seconds(self) -> None:
        w = world(settings=Settings(op_spacing_ms=250))
        w.client.sync([Upload("/a", b"a"), Upload("/b", b"b"), Upload("/c", b"c")])
        self.assertEqual(w.sleeper.calls, [0.25, 0.25])
        self.assertEqual(w.clock.monotonic_ms(), 1_500)

    def test_oplog_record_fields(self) -> None:
        w = world(latency_ms=7)
        w.client.sync([Upload("/a", b"abcd"), Append("/a", b"e")])
        up, app = w.client.oplog.records
        self.assertEqual((up.seq, up.op, up.path, up.status, up.attempts), (1, "upload", "/a", "ok", 1))
        self.assertEqual(up.duration_ms, 7)
        self.assertEqual(up.bytes_up, 4)
        self.assertEqual(app.seq, 2)
        self.assertEqual(up.at, "2030-01-01T00:00:00.007000+00:00")

    def test_error_record(self) -> None:
        w = world(quota_bytes=1)
        with self.assertRaises(StorageFull):
            w.client.upload("/a", b"ab")
        (rec,) = w.client.oplog.records
        self.assertEqual((rec.status, rec.error_code, rec.attempts, rec.bytes_up), ("error", "storage_full", 1, 0))

    def test_connection_lost_discards_session(self) -> None:
        w = world()
        w.server.fail_next("put", ConnectionLost())
        with self.assertRaises(ConnectionLost):
            w.client.upload("/a", b"a")
        self.assertEqual(w.server.open_sessions, 0)
        w.client.upload("/a", b"a")
        self.assertEqual(w.server.sessions_opened, 2)

    def test_validation(self) -> None:
        w = world(settings=Settings(max_file_bytes=3))
        with self.assertRaises(ValidationError):
            w.client.sync([])
        with self.assertRaises(ValidationError):
            w.client.sync(["/a"])  # type: ignore[list-item]
        with self.assertRaises(ValidationError):
            w.client.upload("/a", b"abcd")
        self.assertEqual(w.server.calls, [])
        self.assertEqual(w.server.sessions_opened, 0)

    def test_closed_client(self) -> None:
        w = world()
        with w.client as client:
            client.upload("/a", b"a")
        with self.assertRaises(SyncError):
            w.client.upload("/b", b"b")
        self.assertEqual(w.server.open_sessions, 0)

    def test_oplog_persisted_after_each_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "oplog.jsonl")
            w = world(settings=Settings(oplog_path=path))
            w.client.upload("/a", b"a")
            with self.assertRaises(NotFound):
                w.client.download("/b")
            loaded = OpLog.load(path)
            self.assertEqual([r.status for r in loaded.records], ["ok", "error"])
            self.assertEqual([n for n in os.listdir(tmp)], ["oplog.jsonl"])

    def test_helpers(self) -> None:
        w = world()
        w.client.upload("/a", b"a")
        self.assertEqual(w.client.append("/a", b"b"), 2)
        self.assertEqual(w.client.stat("/a").size, 2)
        w.client.rename("/a", "/b")
        self.assertEqual(w.client.download("/b"), b"ab")
        w.client.delete("/b")
        self.assertEqual(w.server.files, {})
        self.assertEqual(len(w.client.oplog), 6)

    def test_shared_oplog_instance(self) -> None:
        log = OpLog()
        w = world()
        from syncer import FakeTransport, SyncClient

        client = SyncClient(FakeTransport(w.server), clock=w.clock, sleeper=w.sleeper, oplog=log)
        client.upload("/x", b"x")
        self.assertIs(client.oplog, log)
        self.assertEqual(len(log), 1)
