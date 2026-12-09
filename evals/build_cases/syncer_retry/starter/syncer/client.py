"""SyncClient: runs operations against a transport.

``sync(ops)`` is the one code path every request goes through (``upload()``, ``download()`` and
the other helpers are one-operation syncs, ``push()`` syncs a plan):

1. validate the batch and allocate a ``sync_id``;
2. acquire one session from the pool for the whole sync;
3. run the operations in order, waiting ``Settings.op_spacing_ms`` between two operations;
4. each operation is run by ``_run``, which times it with the injected clock and writes exactly
   one oplog record for it (see ``oplog.py``);
5. on a transport error the session goes back to the pool (``discard=True`` when the error
   ``breaks_session``), the error is recorded and re-raised: the sync stops at the first failed
   operation;
6. the oplog is persisted after every sync when ``Settings.oplog_path`` is set.

Time and waiting only come from ``self._clock`` / ``self._sleeper``; durations from settings are
milliseconds and are converted with ``ms_to_seconds`` before reaching a sleep or a timeout.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Iterable, Sequence

from .clock import Clock, Sleeper, SystemClock, SystemSleeper, ms_to_seconds
from .errors import SyncError, TransportError, ValidationError, error_code
from .operations import Append, Delete, Download, Operation, OpResult, Rename, Stat, Upload
from .oplog import OpLog, OpRecord
from .pool import SessionPool
from .settings import Settings
from .transport import Session, Transport

if TYPE_CHECKING:  # pragma: no cover
    from .local_fs import LocalTree
    from .manifest import Manifest


@dataclass(frozen=True)
class SyncResult:
    sync_id: str
    results: list[OpResult] = field(default_factory=list)

    @property
    def bytes_up(self) -> int:
        return sum(r.bytes_up for r in self.results)

    @property
    def bytes_down(self) -> int:
        return sum(r.bytes_down for r in self.results)


class SyncClient:
    def __init__(
        self,
        transport: Transport,
        *,
        settings: Settings | None = None,
        clock: Clock | None = None,
        sleeper: Sleeper | None = None,
        oplog: OpLog | None = None,
    ) -> None:
        self._settings = settings or Settings()
        self._clock = clock or SystemClock()
        self._sleeper = sleeper or SystemSleeper()
        self._pool = SessionPool(transport, self._settings)
        self.oplog = oplog if oplog is not None else OpLog()
        self._sync_counter = 0
        self._closed = False

    # -- lifecycle ------------------------------------------------------------------------------
    @property
    def settings(self) -> Settings:
        return self._settings

    @property
    def pool(self) -> SessionPool:
        return self._pool

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._pool.close()

    def __enter__(self) -> "SyncClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- helpers --------------------------------------------------------------------------------
    def upload(self, path: str, data: bytes) -> OpResult:
        return self.sync([Upload(path, data)]).results[0]

    def download(self, path: str) -> bytes:
        data = self.sync([Download(path)]).results[0].data
        assert data is not None
        return data

    def delete(self, path: str) -> None:
        self.sync([Delete(path)])

    def rename(self, src: str, dst: str) -> OpResult:
        return self.sync([Rename(src, dst)]).results[0]

    def append(self, path: str, data: bytes) -> int:
        size = self.sync([Append(path, data)]).results[0].size
        assert size is not None
        return size

    def stat(self, path: str) -> OpResult:
        return self.sync([Stat(path)]).results[0]

    # -- core -----------------------------------------------------------------------------------
    def sync(self, ops: Iterable[Operation]) -> SyncResult:
        batch = self._validate(ops)
        sync_id = self._next_sync_id()
        results: list[OpResult] = []
        session = self._pool.acquire()
        discard = False
        try:
            for seq, op in enumerate(batch, 1):
                if seq > 1:
                    self._pace()
                results.append(self._run(sync_id, seq, op, session))
        except TransportError as exc:
            discard = exc.breaks_session
            raise
        finally:
            self._pool.release(session, discard=discard)
            self._persist_oplog()
        return SyncResult(sync_id, results)

    def _validate(self, ops: Iterable[Operation]) -> list[Operation]:
        if self._closed:
            raise SyncError("client is closed")
        batch = list(ops)
        if not batch:
            raise ValidationError("nothing to sync")
        for op in batch:
            if not isinstance(op, Operation):
                raise ValidationError(f"not an operation: {op!r}")
            data = getattr(op, "data", None)
            if data is not None and len(data) > self._settings.max_file_bytes:
                raise ValidationError(f"{op.describe()}: {len(data)} bytes exceeds max_file_bytes")
        return batch

    def _next_sync_id(self) -> str:
        self._sync_counter += 1
        return f"sync-{self._sync_counter:06d}"

    def _pace(self) -> None:
        if self._settings.op_spacing_ms:
            self._sleeper.sleep(ms_to_seconds(self._settings.op_spacing_ms))

    def _run(self, sync_id: str, seq: int, op: Operation, session: Session) -> OpResult:
        started = self._clock.monotonic_ms()
        timeout_s = ms_to_seconds(self._settings.request_timeout_ms)
        try:
            result = op.apply(session, timeout_s)
        except SyncError as exc:
            self._record(sync_id, seq, op, started, status="error", attempts=1, error=exc)
            raise
        self._record(sync_id, seq, op, started, status="ok", attempts=1, result=result)
        return result

    def _record(
        self,
        sync_id: str,
        seq: int,
        op: Operation,
        started_ms: int,
        *,
        status: str,
        attempts: int,
        result: OpResult | None = None,
        error: BaseException | None = None,
    ) -> None:
        self.oplog.record(
            OpRecord(
                sync_id=sync_id,
                seq=seq,
                op=op.name,
                path=op.path,
                status=status,
                attempts=attempts,
                duration_ms=self._clock.monotonic_ms() - started_ms,
                bytes_up=result.bytes_up if result else 0,
                bytes_down=result.bytes_down if result else 0,
                error_code=error_code(error) if error is not None else None,
                at=self._clock.now_utc().isoformat(),
            )
        )

    def _persist_oplog(self) -> None:
        if self._settings.oplog_path:
            self.oplog.save(self._settings.oplog_path)

    # -- planning -------------------------------------------------------------------------------
    def push(self, tree: "LocalTree", manifest: "Manifest", prefix: str = "/") -> SyncResult:
        """Upload new/changed local files and delete remote files removed locally."""
        from .planner import plan_push

        listing = self.sync([_List(prefix)]).results[0].data_listing  # type: ignore[attr-defined]
        ops = plan_push(tree.snapshot(), manifest, {st.path: st for st in listing}, prefix=prefix)
        if not ops:
            return SyncResult(self._next_sync_id(), [])
        result = self.sync(ops)
        manifest.apply(result.results, self._clock.now_utc())
        manifest.save()
        return result


@dataclass(frozen=True)
class _ListResult(OpResult):
    data_listing: Sequence = ()


@dataclass(frozen=True)
class _List(Operation):
    path: str
    name = "listdir"
    idempotent = True

    def apply(self, session: Session, timeout_s: float) -> OpResult:
        listing = session.listdir(self.path, timeout_s=timeout_s)
        return _ListResult(self.name, self.path, data_listing=tuple(listing))
