"""Write a bundle: a directory of copied files plus a ``manifest.json``.

A bundle is what an export produces. The caller decides the layout: each :class:`Entry` names the
relative POSIX path (``arcname``) a file gets inside the bundle. Arcnames are used as given; the
caller is responsible for building them from cleaned names (see
:func:`docvault.validation.clean_filename` and :func:`unique_arcname`).
"""

from __future__ import annotations

import json
import os
import shutil
from typing import NamedTuple, Sequence

from .errors import QuotaExceeded

MANIFEST = "manifest.json"


class Entry(NamedTuple):
    arcname: str
    source: str
    size: int


def unique_arcname(name: str, taken: set) -> str:
    """``name``, or ``stem (2).ext``, ``stem (3).ext`` ... if it is already in ``taken``; adds it."""
    candidate = name
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem:
        stem, ext = name, ""
    n = 1
    while candidate.lower() in taken:
        n += 1
        candidate = f"{stem} ({n}).{ext}" if ext else f"{stem} ({n})"
    taken.add(candidate.lower())
    return candidate


def write_bundle(dest_dir: str, entries: Sequence[Entry], *, max_bytes: int | None = None) -> dict:
    """Copy every entry into ``dest_dir`` and write the manifest; return the manifest.

    ``entries`` is a sequence of :class:`Entry`. With ``max_bytes`` the total size is checked
    before anything is written, so a bundle that is too large leaves no partial output.
    """
    if max_bytes is not None:
        total = sum(entry.size for entry in entries)
        if total > max_bytes:
            raise QuotaExceeded(f"export of {total} bytes is larger than {max_bytes}", total=total)
    os.makedirs(dest_dir, exist_ok=True)
    files = []
    for entry in entries:
        target = os.path.join(dest_dir, *entry.arcname.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(entry.source, target)
        files.append({"name": entry.arcname, "size": entry.size})
    manifest = {"files": files, "count": len(files), "bytes": sum(f["size"] for f in files)}
    tmp = os.path.join(dest_dir, MANIFEST + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
    os.replace(tmp, os.path.join(dest_dir, MANIFEST))
    return manifest


def read_manifest(dest_dir: str) -> dict:
    with open(os.path.join(dest_dir, MANIFEST), encoding="utf-8") as handle:
        return json.load(handle)
