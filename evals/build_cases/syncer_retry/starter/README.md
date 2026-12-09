# syncer

Client library for the file sync service: upload, download, delete, rename and append remote
files over a pluggable transport, push a local directory using a manifest, and keep an operation
log that the `syncer` CLI can summarize.

```python
from syncer import FakeServer, FakeTransport, SyncClient, Upload, Download

server = FakeServer()
with SyncClient(FakeTransport(server)) as client:
    client.upload("/notes/today.md", b"# Today\n")
    result = client.sync([Upload("/a.txt", b"a"), Download("/notes/today.md")])
    print(result.sync_id, [r.op for r in result.results])
```

Inspect an operation log:

```
python3 -m syncer.cli summary ~/.syncer/oplog.jsonl
python3 -m syncer.cli log ~/.syncer/oplog.jsonl --failed
```

Run the tests with `python3 -m unittest`. See `docs/ARCHITECTURE.md` and `CONTRIBUTING.md`.
