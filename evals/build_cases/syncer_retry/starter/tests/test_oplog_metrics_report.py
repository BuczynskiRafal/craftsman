import os
import tempfile
import unittest

from syncer import OpLog, OpRecord, summarize
from syncer.errors import NotFound, ServerBusy, StorageFull
from syncer.metrics import summarize_by_sync
from syncer.report import describe_error, human_bytes, render_log, render_summary


def rec(seq: int, op: str = "upload", status: str = "ok", attempts: int = 1, **kw: object) -> OpRecord:
    defaults = {"sync_id": "sync-000001", "path": f"/f{seq}", "duration_ms": 10}
    defaults.update(kw)
    if status == "error":
        defaults.setdefault("error_code", "timeout")
    return OpRecord(seq=seq, op=op, status=status, attempts=attempts, **defaults)  # type: ignore[arg-type]


class OpRecordTests(unittest.TestCase):
    def test_invariants(self) -> None:
        with self.assertRaises(ValueError):
            rec(1, status="weird")
        with self.assertRaises(ValueError):
            rec(1, attempts=0)
        with self.assertRaises(ValueError):
            OpRecord("s", 1, "upload", "/a", "error", 1, 0)

    def test_roundtrip(self) -> None:
        log = OpLog([rec(1, bytes_up=3), rec(2, "download", "error", attempts=3)])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "log.jsonl")
            log.save(path)
            again = OpLog.load(path)
        self.assertEqual(again.records, log.records)

    def test_load_missing_and_bad(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(len(OpLog.load(os.path.join(tmp, "none.jsonl"))), 0)
            bad = os.path.join(tmp, "bad.jsonl")
            with open(bad, "w", encoding="utf-8") as fh:
                fh.write('{"sync_id": "s"}\n')
            with self.assertRaises(ValueError):
                OpLog.load(bad)

    def test_for_sync_and_ids(self) -> None:
        log = OpLog([rec(1), rec(1, sync_id="sync-000002"), rec(2)])
        self.assertEqual(log.sync_ids(), ["sync-000001", "sync-000002"])
        self.assertEqual(len(log.for_sync("sync-000001")), 2)


class MetricsTests(unittest.TestCase):
    def test_summary_counts_operations(self) -> None:
        records = [
            rec(1, bytes_up=10),
            rec(2, "download", attempts=3, bytes_down=5),
            rec(3, "append", "error", attempts=2, error_code="timeout"),
        ]
        s = summarize(records)
        self.assertEqual((s.operations, s.succeeded, s.failed), (3, 2, 1))
        self.assertEqual((s.retried_operations, s.extra_attempts), (2, 3))
        self.assertEqual((s.bytes_up, s.bytes_down), (10, 5))
        self.assertEqual(s.by_op, {"append": 1, "download": 1, "upload": 1})
        self.assertEqual(s.errors, {"timeout": 1})
        self.assertAlmostEqual(s.failure_rate, 1 / 3)
        self.assertEqual(s.duration_ms, 30)

    def test_empty(self) -> None:
        s = summarize([])
        self.assertEqual(s.operations, 0)
        self.assertEqual(s.failure_rate, 0.0)

    def test_by_sync(self) -> None:
        out = summarize_by_sync([rec(1), rec(1, sync_id="sync-000002", status="error")])
        self.assertEqual(out["sync-000002"].failed, 1)
        self.assertEqual(out["sync-000001"].failed, 0)


class ReportTests(unittest.TestCase):
    def test_human_bytes(self) -> None:
        self.assertEqual(human_bytes(12), "12 B")
        self.assertEqual(human_bytes(2048), "2.0 KiB")
        self.assertEqual(human_bytes(5 * 1024 * 1024), "5.0 MiB")

    def test_render_summary(self) -> None:
        text = render_summary(summarize([rec(1, attempts=2), rec(2, status="error")]))
        self.assertIn("operations: 2 (1 ok, 1 failed)", text)
        self.assertIn("retried:    1 operation(s), 1 extra attempt(s)", text)
        self.assertIn("errors:     timeout=1", text)

    def test_render_log(self) -> None:
        text = render_log([rec(1, attempts=3), rec(2, status="error", error_code="not_found")])
        lines = text.splitlines()
        self.assertEqual(lines[0], "sync-000001 #1   upload   /f1 ok x3 10ms")
        self.assertEqual(lines[1], "sync-000001 #2   upload   /f2 error:not_found 10ms")

    def test_describe_error(self) -> None:
        self.assertIn("temporary", describe_error(ServerBusy()))
        self.assertIn("permanent", describe_error(StorageFull()))
        self.assertIn("permanent", describe_error(NotFound(path="/a")))
        self.assertTrue(describe_error(KeyError("k")).startswith("internal error"))
