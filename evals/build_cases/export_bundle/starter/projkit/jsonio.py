"""Deterministic JSON.

Artifacts projkit produces must be reproducible: exporting the same project
state twice, on any day, on any machine, gives byte-identical output. That is
what lets users diff exports, dedupe them in backups and sign them. So:

* JSON is serialized only with :func:`dumps_canonical` / :func:`dump_bytes`:
  sorted keys, two-space indent, UTF-8 (no ``\\u`` escapes), LF newlines and a
  trailing newline.
* Nothing time-dependent goes into an artifact except timestamps that are part
  of the project state (``created_at``/``updated_at``). Never the current time.

Parsing goes through :func:`loads`, which turns any decoding problem into a
``ManifestError`` (callers never see ``JSONDecodeError``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import ManifestError


def dumps_canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2, separators=(",", ": ")) + "\n"


def dump_bytes(obj: Any) -> bytes:
    return dumps_canonical(obj).encode("utf-8")


def dumps_compact(obj: Any) -> str:
    """Single-line canonical form (audit log lines, digests)."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def loads(data: bytes | str, *, what: str = "document") -> Any:
    try:
        text = data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else data
        return json.loads(text)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ManifestError(f"{what} is not valid UTF-8 JSON: {exc}") from exc


def load_path(path: Path | str, *, what: str = "document") -> Any:
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError as exc:
        raise ManifestError(f"{what} not found: {path}") from exc
    except IsADirectoryError as exc:
        raise ManifestError(f"{what} is a directory: {path}") from exc
    return loads(raw, what=what)
