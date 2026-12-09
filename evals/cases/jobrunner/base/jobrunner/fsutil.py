"""File helpers.

Rule of the project (see CONTRIBUTING.md): a file that jobrunner reads back later (the state
file, run records in the result store) is only ever written with :func:`atomic_write_text` or
:func:`atomic_write_json`, so a crash or a full disk leaves the previous version in place, never a
truncated file. :func:`write_json` is for exports that are written once for a person to read.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

_MISSING = object()


def ensure_dir(path: Path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def atomic_write_text(path: Path, text: str) -> None:
    """Replace ``path`` with ``text`` atomically (temp file in the same directory + rename)."""
    path = Path(path)
    ensure_dir(path.parent)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def dump_json(data: Any) -> str:
    return json.dumps(data, indent=2, sort_keys=True, default=str) + "\n"


def atomic_write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, dump_json(data))


def write_json(path: Path, data: Any) -> None:
    """Plain (not atomic) write of ``data`` as JSON, for exports such as ``history --export``."""
    path = Path(path)
    ensure_dir(path.parent)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(dump_json(data))


def read_json(path: Path, default: Any = _MISSING) -> Any:
    """The JSON in ``path``; ``default`` when the file does not exist (FileNotFoundError without)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        if default is _MISSING:
            raise
        return default
    return json.loads(text)
