"""Error hierarchy for the sync client.

Everything this package raises derives from ``SyncError``. Failures reported by a transport are
``TransportError`` subclasses and carry three class-level facts that callers must use instead of
guessing from the class name or the status family:

``retryable``
    Sending the same request again later may succeed. This is decided per class, not per status
    family: ``StorageFull`` is a 5xx answer but it is permanent (the account is out of space and
    nothing changes by waiting), while ``ServerBusy`` is a 5xx answer that is transient.
``breaks_session``
    The session that raised the error is dead. Release it with ``pool.release(session,
    discard=True)`` and acquire a new one; every further call on the dead session fails.
``outcome_unknown``
    The request may or may not have been applied on the server (the answer was lost). Only an
    operation whose ``idempotent`` flag is set (see ``operations.py``) may be sent again after
    such an error; resending anything else can apply it twice.

Errors that are not transport errors (``ValidationError``, ``ConfigError``) are bugs in the input
or the configuration and are never worth resending.
"""

from __future__ import annotations


class SyncError(Exception):
    """Base class of every error raised by ``syncer``."""

    code = "sync_error"


class ConfigError(SyncError):
    """Invalid settings or client configuration."""

    code = "config"


class ValidationError(SyncError):
    """Invalid local input: a bad path, an empty operation list, oversized data."""

    code = "validation"


class TransportError(SyncError):
    """A failure reported by (or while talking to) the remote side."""

    code = "transport"
    status = 0
    retryable = False
    breaks_session = False
    outcome_unknown = False

    def __init__(self, message: str = "", *, path: str | None = None) -> None:
        self.path = path
        text = message or self.code
        if path:
            text = f"{text} ({path})"
        super().__init__(text)


class ConnectionLost(TransportError):
    """The connection dropped mid-request; the session is gone and the outcome unknown."""

    code = "connection_lost"
    retryable = True
    breaks_session = True
    outcome_unknown = True


class RequestTimeout(TransportError):
    """The server did not answer within the request timeout (the request may have been applied)."""

    code = "timeout"
    status = 504
    retryable = True
    outcome_unknown = True


class ServerError(TransportError):
    """Generic 5xx answer. Retryable unless a subclass says otherwise."""

    code = "server_error"
    status = 500
    retryable = True
    outcome_unknown = True


class ServerBusy(ServerError):
    """503: the server refused the request before processing it (safe to resend any request)."""

    code = "busy"
    status = 503
    outcome_unknown = False

    def __init__(self, message: str = "", *, path: str | None = None, retry_after_ms: int | None = None) -> None:
        super().__init__(message, path=path)
        self.retry_after_ms = retry_after_ms


class StorageFull(ServerError):
    """507: the account is out of space. Permanent until the user frees space."""

    code = "storage_full"
    status = 507
    retryable = False
    outcome_unknown = False


class ClientError(TransportError):
    """4xx answers: the request itself is wrong. Never retryable."""

    code = "client_error"
    status = 400


class NotFound(ClientError):
    code = "not_found"
    status = 404


class PermissionDenied(ClientError):
    code = "permission_denied"
    status = 403


class Conflict(ClientError):
    """409: the remote file changed (version mismatch) or the target already exists."""

    code = "conflict"
    status = 409


class PayloadTooLarge(ClientError):
    code = "payload_too_large"
    status = 413


def is_retryable(exc: BaseException) -> bool:
    """True when ``exc`` is a transport error that may succeed if the request is sent again."""
    return isinstance(exc, TransportError) and exc.retryable


def error_code(exc: BaseException) -> str:
    """Stable short code for logs and metrics (``"internal"`` for foreign exceptions)."""
    return exc.code if isinstance(exc, SyncError) else "internal"
