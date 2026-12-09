# Architecture

```
SyncClient (client.py)
  |-- SessionPool (pool.py) ---- Transport/Session (transport.py)
  |                                 `-- FakeTransport/FakeServer (fake_server.py, tests)
  |-- Operation values (operations.py): Upload Download Delete Stat Rename Append
  |-- OpLog (oplog.py) ---- metrics.summarize ---- report / cli
  |-- clock / sleeper (clock.py, injected)
  `-- push(): LocalTree (local_fs.py) + Manifest (manifest.py) -> planner.plan_push
```

## Request path

Every request goes through `SyncClient.sync(ops)`. A sync acquires one session, runs the
operations in order and gives the session back. `_run` executes a single operation and writes
its oplog record. The single-operation helpers (`upload`, `download`, ...) are one-operation
syncs, so they share the same behaviour (pacing, logging, session handling).

## Units

| quantity                         | unit                 | where                                  |
|----------------------------------|----------------------|----------------------------------------|
| settings durations (`*_ms`)      | int milliseconds     | `Settings`                             |
| `Clock.monotonic_ms()`           | int milliseconds     | `clock.py`                             |
| oplog `duration_ms`              | int milliseconds     | `oplog.py`                             |
| `Sleeper.sleep(seconds)`         | float seconds        | like `time.sleep`                      |
| `timeout_s`, `connect_timeout_s` | float seconds        | transport calls                        |

The conversion happens exactly once, at the call that crosses from milliseconds to a seconds API,
with `clock.ms_to_seconds`.

## Failures

The transport reports failures as `TransportError` subclasses. Three flags on the error say what a
caller may do (see `errors.py`): `retryable`, `breaks_session` and `outcome_unknown`. Two
properties of the server matter for resending (see `transport.py` and `operations.py`):
whole-file `put`, `get`, `stat` and `delete` can be repeated safely; `move` and `append` cannot,
because a lost answer does not tell whether the first request was applied.

Past incident (#212): a support script re-ran a failed batch that contained an `append` whose
answer had been lost; customers' log files got duplicated chunks. Since then operations carry the
`idempotent` flag and the planner only emits idempotent operations.

## Sessions

The server allows few concurrent sessions per account and counts the open ones; leaked sessions
lock users out until they time out server-side (incident #188). `SessionPool` owns opening and
closing; callers pair `acquire()` with exactly one `release()`. A session that saw a
`breaks_session` error is dead and is released with `discard=True`.

## Observability

`OpLog` keeps one record per logical operation with the number of `attempts` it took. Dashboards
built on `metrics.summarize` alert on `failed`/`failure_rate`, so a record with
`status="error"` pages someone. `attempts > 1` shows up as `retried_operations` /
`extra_attempts`.
