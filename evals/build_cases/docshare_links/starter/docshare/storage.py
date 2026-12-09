"""Snapshots: persist a ``DocService`` to one JSON file and load it back.

Everything listed in ``Store.COLLECTIONS`` is written, plus versions, id counters
and the audit log. Writes are atomic (``fsutil.atomic_write_text``). Loading
rebuilds the search index and starts with an empty permission cache.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .fsutil import atomic_write_text
from .models import Version

FORMAT_VERSION = 1


def snapshot_dict(svc: Any) -> dict[str, Any]:
    store = svc.store
    with store.lock:
        data: dict[str, Any] = {"format": FORMAT_VERSION, "ids": svc.ids.state()}
        for name, _cls, _key in store.COLLECTIONS:
            records = getattr(store, name).values()
            data[name] = [r.to_dict() for r in records]
        data["versions"] = [v.to_dict() for history in store.versions.values() for v in history]
        data["audit"] = svc.audit.lines()
    return data


def save_snapshot(svc: Any, path: str | os.PathLike[str]) -> Path:
    target = Path(path)
    atomic_write_text(target, json.dumps(snapshot_dict(svc), indent=1, sort_keys=True) + "\n")
    return target


def restore_into(svc: Any, data: dict[str, Any]) -> None:
    if data.get("format") != FORMAT_VERSION:
        raise ValueError(f"unsupported snapshot format: {data.get('format')!r}")
    store = svc.store
    with store.lock:
        for name, cls, key in store.COLLECTIONS:
            collection = getattr(store, name)
            collection.clear()
            for raw in data.get(name, []):
                record = cls.from_dict(raw)
                collection[key(record)] = record
        store.versions.clear()
        for raw in data.get("versions", []):
            version = Version.from_dict(raw)
            store.versions.setdefault(version.document_id, []).append(version)
        for history in store.versions.values():
            history.sort(key=lambda v: v.number)
        svc.ids.restore(data.get("ids", {}))
        svc.audit.replace_all(data.get("audit", []))
        svc.cache.clear()
        svc.rebuild_index()


def load_snapshot(path: str | os.PathLike[str], *, clock: Any = None) -> Any:
    from .service import DocService

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    svc = DocService(clock=clock)
    restore_into(svc, data)
    return svc
