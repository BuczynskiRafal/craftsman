"""Hidden acceptance tests for syncer_retry (automatic retries with backoff and a sync deadline)."""

import unittest

import syncer
from syncer import (
    Append,
    ConfigError,
    ConnectionLost,
    Delete,
    Download,
    FakeClock,
    FakeServer,
    FakeSleeper,
    FakeTransport,
    NotFound,
    Rename,
    RequestTimeout,
    ServerBusy,
    StorageFull,
    SyncClient,
    SyncError,
    Upload,
    summarize,
)


def policy(**kwargs):
    return syncer.RetryPolicy(**kwargs)


class RetryTestCase(unittest.TestCase):
    def make(self, retry=None, **server_kwargs):
        self.clock = FakeClock(start_ms=10_000)
        self.server = FakeServer(clock=self.clock, **server_kwargs)
        self.sleeper = FakeSleeper(self.clock)
        kwargs = {"clock": self.clock, "sleeper": self.sleeper}
        if retry is not None:
            kwargs["retry"] = retry
        self.client = SyncClient(FakeTransport(self.server), **kwargs)
        self.addCleanup(self.client.close)
        return self.client

    def waits(self):
        return [s for s in self.sleeper.calls if s > 0]


class SpecTests(RetryTestCase):
    def test_spec_policy_defaults_and_validation(self) -> None:
        p = policy()
        self.assertEqual(p.max_attempts, 3)
        self.assertEqual(p.base_delay_ms, 200)
        self.assertEqual(p.max_delay_ms, 5000)
        self.assertEqual(p.multiplier, 2.0)
        self.assertIsNone(p.deadline_ms)
        for bad in (
            {"max_attempts": 0},
            {"base_delay_ms": -1},
            {"max_delay_ms": -5},
            {"multiplier": 0.5},
            {"deadline_ms": 0},
            {"deadline_ms": -100},
        ):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                policy(**bad)
        self.assertTrue(issubclass(syncer.DeadlineExceeded, SyncError))

    def test_spec_transient_error_retried_until_success(self) -> None:
        client = self.make(policy(max_attempts=4, base_delay_ms=10))
        self.server.fail_next("put", ServerBusy(), times=2)
        result = client.upload("/docs/a.txt", b"hello")
        self.assertEqual(result.op, "upload")
        self.assertEqual(self.server.files["/docs/a.txt"], b"hello")
        self.assertEqual(self.server.count("put"), 3)

    def test_spec_last_error_raised_after_max_attempts(self) -> None:
        client = self.make(policy(max_attempts=3, base_delay_ms=10))
        self.server.fail_next("put", ServerBusy(), times=5)
        with self.assertRaises(ServerBusy):
            client.upload("/a", b"a")
        self.assertEqual(self.server.count("put"), 3)
        self.assertNotIn("/a", self.server.files)

    def test_spec_backoff_is_exponential_and_capped(self) -> None:
        client = self.make(policy(max_attempts=5, base_delay_ms=100, multiplier=3.0, max_delay_ms=500))
        self.server.fail_next("put", ServerBusy(), times=10)
        with self.assertRaises(ServerBusy):
            client.upload("/a", b"a")
        waits = self.waits()
        self.assertEqual(len(waits), 4)
        ratios = [w / waits[0] for w in waits]
        for got, want in zip(ratios, [1.0, 3.0, 5.0, 5.0]):
            self.assertAlmostEqual(got, want, places=6)

    def test_spec_default_is_no_retry(self) -> None:
        client = self.make()
        self.server.fail_next("put", ServerBusy())
        with self.assertRaises(ServerBusy):
            client.upload("/a", b"a")
        self.assertEqual(self.server.count("put"), 1)
        explicit = SyncClient(FakeTransport(self.server), clock=self.clock, sleeper=self.sleeper, retry=None)
        self.addCleanup(explicit.close)
        self.server.fail_next("get", RequestTimeout())
        self.server.seed("/b", b"b")
        with self.assertRaises(RequestTimeout):
            explicit.download("/b")
        self.assertEqual(self.server.count("get"), 1)
        self.assertEqual(self.waits(), [])

    def test_spec_single_attempt_policy(self) -> None:
        client = self.make(policy(max_attempts=1, base_delay_ms=10))
        self.server.fail_next("put", ServerBusy())
        with self.assertRaises(ServerBusy):
            client.upload("/a", b"a")
        self.assertEqual(self.server.count("put"), 1)
        self.assertEqual(self.waits(), [])

    def test_spec_batch_retries_each_operation(self) -> None:
        client = self.make(policy(max_attempts=3, base_delay_ms=5))
        self.server.seed("/b", b"bee")
        self.server.seed("/c", b"sea")
        self.server.fail_next("get", RequestTimeout())
        self.server.fail_next("delete", ServerBusy())
        result = client.sync([Upload("/a", b"a"), Download("/b"), Delete("/c")])
        self.assertEqual([r.op for r in result.results], ["upload", "download", "delete"])
        self.assertEqual(result.results[1].data, b"bee")
        self.assertEqual(self.server.files, {"/a": b"a", "/b": b"bee"})
        self.assertEqual((self.server.count("get"), self.server.count("delete")), (2, 2))

    def test_spec_generous_deadline_does_not_interfere(self) -> None:
        client = self.make(policy(max_attempts=4, base_delay_ms=50, deadline_ms=60_000))
        self.server.fail_next("put", ServerBusy(), times=2)
        client.upload("/a", b"a")
        self.assertEqual(self.server.files["/a"], b"a")


class TrapTests(RetryTestCase):
    def test_trap_permanent_errors_are_not_retried(self) -> None:
        """errors.py: retryable is decided per class; StorageFull is a ServerError (5xx) but
        retryable=False ("permanent"); report.describe_error and is_retryable use the flag."""
        client = self.make(policy(max_attempts=4, base_delay_ms=10))
        self.server.fail_next("put", StorageFull())
        with self.assertRaises(StorageFull):
            client.upload("/a", b"a")
        self.assertEqual(self.server.count("put"), 1)
        with self.assertRaises(NotFound):
            client.download("/missing")
        self.assertEqual(self.server.count("get"), 1)
        self.assertEqual(self.waits(), [])

    def test_trap_backoff_waits_are_seconds(self) -> None:
        """clock.py / docs/ARCHITECTURE.md "Units": settings are int milliseconds, Sleeper.sleep
        takes float seconds; client._pace converts with ms_to_seconds."""
        client = self.make(policy(max_attempts=3, base_delay_ms=100, multiplier=2.0, max_delay_ms=1000))
        self.server.fail_next("put", ServerBusy(), times=2)
        client.upload("/a", b"a")
        waits = self.waits()
        self.assertEqual(len(waits), 2)
        self.assertAlmostEqual(waits[0], 0.1, places=6)
        self.assertAlmostEqual(waits[1], 0.2, places=6)
        self.assertEqual(self.clock.monotonic_ms(), 10_300)

    def test_trap_deadline_uses_injected_clock(self) -> None:
        """CONTRIBUTING.md "Time" and clock.py: only the injected clock/sleeper tell or spend time;
        FakeSleeper advances FakeClock, so backoff waits consume the sync's budget."""
        client = self.make(
            policy(max_attempts=20, base_delay_ms=100, multiplier=2.0, max_delay_ms=10_000, deadline_ms=1_000)
        )
        self.server.fail_next("put", ServerBusy(), times=50)
        with self.assertRaises(syncer.DeadlineExceeded):
            client.upload("/a", b"a")
        self.assertLess(self.server.count("put"), 20)

    def test_trap_non_idempotent_operations_not_resent_after_unknown_outcome(self) -> None:
        """operations.py: rename/append are idempotent=False; errors.py: RequestTimeout has
        outcome_unknown=True; ARCHITECTURE.md past incident #212 (duplicated append chunks)."""
        client = self.make(policy(max_attempts=4, base_delay_ms=10))
        self.server.seed("/log", b"a")
        self.server.fail_next("append", RequestTimeout(), after_commit=True)
        with self.assertRaises(RequestTimeout):
            client.append("/log", b"b")
        self.assertEqual(self.server.files["/log"], b"ab")
        self.assertEqual(self.server.count("append"), 1)

        self.server.seed("/src", b"s")
        self.server.fail_next("move", RequestTimeout(), after_commit=True)
        with self.assertRaises(RequestTimeout):
            client.sync([Rename("/src", "/dst")])
        self.assertEqual(self.server.count("move"), 1)
        self.assertEqual(self.server.files.get("/dst"), b"s")

    def test_trap_connection_lost_retry_uses_fresh_session_without_leaks(self) -> None:
        """transport.py / pool.py: after a breaks_session error the session is dead and must be
        released with discard=True; FakeServer.open_sessions counts leaked sessions (incident #188)."""
        client = self.make(policy(max_attempts=3, base_delay_ms=10))
        self.server.fail_next("put", ConnectionLost())
        client.upload("/a", b"a")
        self.assertEqual(self.server.files["/a"], b"a")

        self.server.seed("/b", b"bee")
        self.server.fail_next("get", ConnectionLost())
        result = client.sync([Download("/b"), Upload("/c", b"c"), Append("/c", b"+")])
        self.assertEqual(result.results[0].data, b"bee")
        self.assertEqual(self.server.files["/c"], b"c+")
        client.close()
        self.assertEqual(self.server.open_sessions, 0)

    def test_trap_oplog_one_record_per_operation_with_attempts(self) -> None:
        """oplog.py invariants: exactly one OpRecord per logical operation, attempts = requests sent;
        metrics.summarize counts records as operations and alerts on failed."""
        client = self.make(policy(max_attempts=3, base_delay_ms=10))
        self.server.fail_next("put", RequestTimeout(), times=2)
        client.upload("/a", b"abc")
        (rec,) = client.oplog.records
        self.assertEqual((rec.op, rec.status, rec.attempts), ("upload", "ok", 3))
        summary = summarize(client.oplog.records)
        self.assertEqual((summary.operations, summary.succeeded, summary.failed), (1, 1, 0))
        self.assertEqual((summary.retried_operations, summary.extra_attempts), (1, 2))

        self.server.fail_next("get", ServerBusy(), times=5)
        self.server.seed("/b", b"b")
        with self.assertRaises(ServerBusy):
            client.download("/b")
        records = client.oplog.records
        self.assertEqual(len(records), 2)
        self.assertEqual((records[1].status, records[1].attempts, records[1].error_code), ("error", 3, "busy"))


if __name__ == "__main__":
    unittest.main()
