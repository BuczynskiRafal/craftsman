# Contributing

## Ground rules

- Python 3.10+, standard library only. No new runtime dependencies.
- `python3 -m unittest` must stay green. Tests use `FakeServer`/`FakeTransport`, `FakeClock`
  and `FakeSleeper`; a test must never really sleep or open a socket.
- Public names are exported from `syncer/__init__.py`.

## Conventions

1. **Time.** Only the injected `clock` and `sleeper` tell or spend time. No `time.time()`,
   `time.monotonic()` or `time.sleep()` outside `clock.py`.
2. **Units.** Settings and records hold durations as `int` milliseconds (`*_ms`). Sleep and
   timeout APIs take float seconds. Convert at the call site with `ms_to_seconds`.
3. **Errors.** Raise `SyncError` subclasses. Decide what to do with a transport error from its
   flags (`retryable`, `breaks_session`, `outcome_unknown`), never from its class family or
   status code. See the table in `syncer/errors.py`.
4. **Sessions.** Get sessions from the pool and give every one back exactly once. A session that
   raised a `breaks_session` error goes back with `discard=True`.
5. **Operations.** New operation types declare `idempotent` honestly (see the table in
   `syncer/operations.py`).
6. **Oplog.** Records are written by `SyncClient._record`; see the invariants in `syncer/oplog.py`.
7. **Files.** Local writes go through `atomic.atomic_write_bytes/_text`.

## Review checklist

- Does the change keep `tests/test_starter.py` and the CLI output stable?
- Are there tests for the failure paths (scripted with `FakeServer.fail_next`), not only the happy
  path?
- After the test, is `server.open_sessions` back to 0 once the client is closed?
