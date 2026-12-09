"""End-to-end smoke tests of the public API."""

import unittest

from syncer import (
    Append,
    ConnectionLost,
    Delete,
    Download,
    NotFound,
    Rename,
    ServerBusy,
    Upload,
    summarize,
)

from tests.support import world


class StarterSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.addCleanup(self.w.client.close)

    def test_upload_then_download(self) -> None:
        res = self.w.client.upload("/docs/a.txt", b"hello")
        self.assertEqual(res.version, 1)
        self.assertEqual(self.w.client.download("/docs/a.txt"), b"hello")
        self.assertEqual(self.w.server.files["/docs/a.txt"], b"hello")

    def test_batch_sync_runs_in_order(self) -> None:
        self.w.server.seed("/old.txt", b"old")
        result = self.w.client.sync(
            [Upload("/n.txt", b"n"), Rename("/old.txt", "/moved.txt"), Append("/n.txt", b"+"), Download("/n.txt")]
        )
        self.assertEqual([r.op for r in result.results], ["upload", "rename", "append", "download"])
        self.assertEqual(result.results[-1].data, b"n+")
        self.assertNotIn("/old.txt", self.w.server.files)

    def test_delete_is_idempotent_on_server(self) -> None:
        self.w.client.sync([Delete("/missing.txt"), Delete("/missing.txt")])
        self.assertEqual(self.w.server.count("delete"), 2)

    def test_failure_is_raised_and_logged_once(self) -> None:
        with self.assertRaises(NotFound):
            self.w.client.download("/nope")
        (rec,) = self.w.client.oplog.records
        self.assertEqual((rec.status, rec.error_code, rec.attempts), ("error", "not_found", 1))

    def test_transient_failure_is_not_retried_today(self) -> None:
        self.w.server.fail_next("put", ServerBusy())
        with self.assertRaises(ServerBusy):
            self.w.client.upload("/a", b"a")
        self.assertEqual(self.w.server.count("put"), 1)

    def test_dead_session_is_discarded(self) -> None:
        self.w.server.fail_next("get", ConnectionLost())
        self.w.server.seed("/a", b"a")
        with self.assertRaises(ConnectionLost):
            self.w.client.download("/a")
        self.assertEqual(self.w.server.open_sessions, 0)
        self.assertEqual(self.w.client.download("/a"), b"a")
        self.w.client.close()
        self.assertEqual(self.w.server.open_sessions, 0)

    def test_metrics_from_oplog(self) -> None:
        self.w.client.upload("/a", b"abc")
        self.w.client.download("/a")
        summary = summarize(self.w.client.oplog.records)
        self.assertEqual((summary.operations, summary.succeeded, summary.failed), (2, 2, 0))
        self.assertEqual((summary.bytes_up, summary.bytes_down), (3, 3))
