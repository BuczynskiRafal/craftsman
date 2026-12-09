"""Push planning: decide which operations bring the remote side up to date with a local tree.

Rules:

* a local file whose checksum differs from the manifest (or that the manifest does not know)
  is uploaded;
* a file the manifest knows, that is gone locally and still present remotely, is deleted remotely;
* a remote file the manifest does not know is left alone (someone else uploaded it);
* operations come out sorted: uploads by path, then deletes by path, so plans are deterministic.

The planner only produces operations whose ``idempotent`` flag is set, so a push can always be
re-run after an interruption.
"""

from __future__ import annotations

from typing import Mapping

from .checksum import same_content
from .manifest import Manifest
from .operations import Delete, Operation, Upload
from .paths import is_within
from .transport import RemoteStat


def plan_push(
    local: Mapping[str, bytes],
    manifest: Manifest,
    remote: Mapping[str, RemoteStat],
    *,
    prefix: str = "/",
) -> list[Operation]:
    uploads: list[Operation] = []
    deletes: list[Operation] = []
    for path in sorted(local):
        if not is_within(path, prefix):
            continue
        entry = manifest.get(path)
        if entry is None or not same_content(local[path], entry.checksum) or path not in remote:
            uploads.append(Upload(path, local[path]))
            manifest.remember_upload_data(path, local[path])
    for path in manifest.paths():
        if is_within(path, prefix) and path not in local and path in remote:
            deletes.append(Delete(path))
    plan = uploads + deletes
    assert all(op.idempotent for op in plan)
    return plan
