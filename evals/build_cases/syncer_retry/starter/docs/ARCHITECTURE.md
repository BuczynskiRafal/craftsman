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

## Failures

The transport reports failures as `TransportError` subclasses (`errors.py`). A failed operation
stops its sync; the caller decides whether to run it again.

## Push

`push()` lists the remote side, plans uploads and deletes against the local tree and the
manifest (`planner.py`), runs the plan as one sync and records the result in the manifest.

## Observability

`OpLog` records what the client did. `metrics.summarize` turns records into the numbers the
dashboards and the `syncer summary` command show; `report` formats them.
