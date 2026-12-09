import unittest

from syncer import errors
from syncer.errors import (
    ClientError,
    ConfigError,
    ConnectionLost,
    NotFound,
    RequestTimeout,
    ServerBusy,
    ServerError,
    StorageFull,
    SyncError,
    TooManyRequests,
    TransportError,
    ValidationError,
    error_code,
    is_retryable,
)


class ErrorFlagTests(unittest.TestCase):
    def test_every_error_is_a_sync_error(self) -> None:
        for name in dir(errors):
            obj = getattr(errors, name)
            if isinstance(obj, type) and issubclass(obj, Exception):
                self.assertTrue(issubclass(obj, SyncError), name)

    def test_retryable_classes(self) -> None:
        self.assertTrue(is_retryable(ConnectionLost()))
        self.assertTrue(is_retryable(RequestTimeout()))
        self.assertTrue(is_retryable(ServerBusy()))
        self.assertTrue(is_retryable(ServerError()))

    def test_permanent_classes(self) -> None:
        self.assertFalse(is_retryable(NotFound()))
        self.assertFalse(is_retryable(StorageFull()))
        self.assertFalse(is_retryable(ValidationError("x")))
        self.assertFalse(is_retryable(ConfigError("x")))
        self.assertFalse(is_retryable(ValueError("x")))

    def test_storage_full_is_a_permanent_server_error(self) -> None:
        exc = StorageFull()
        self.assertIsInstance(exc, ServerError)
        self.assertEqual(exc.status, 507)
        self.assertFalse(exc.retryable)

    def test_rate_limited_is_a_retryable_client_error(self) -> None:
        exc = TooManyRequests()
        self.assertIsInstance(exc, ClientError)
        self.assertEqual((exc.status, exc.code), (429, "rate_limited"))
        self.assertTrue(is_retryable(exc))
        self.assertFalse(exc.outcome_unknown)

    def test_session_and_outcome_flags(self) -> None:
        self.assertTrue(ConnectionLost.breaks_session)
        self.assertFalse(RequestTimeout.breaks_session)
        self.assertTrue(ConnectionLost.outcome_unknown)
        self.assertTrue(RequestTimeout.outcome_unknown)
        self.assertFalse(ServerBusy.outcome_unknown)
        self.assertFalse(NotFound.outcome_unknown)

    def test_message_and_path(self) -> None:
        exc = NotFound(path="/a")
        self.assertEqual(str(exc), "not_found (/a)")
        self.assertEqual(exc.path, "/a")
        self.assertEqual(str(TransportError("boom")), "boom")

    def test_server_busy_retry_after(self) -> None:
        self.assertIsNone(ServerBusy().retry_after_ms)
        self.assertEqual(ServerBusy(retry_after_ms=250).retry_after_ms, 250)

    def test_error_code(self) -> None:
        self.assertEqual(error_code(RequestTimeout()), "timeout")
        self.assertEqual(error_code(StorageFull()), "storage_full")
        self.assertEqual(error_code(KeyError("x")), "internal")
