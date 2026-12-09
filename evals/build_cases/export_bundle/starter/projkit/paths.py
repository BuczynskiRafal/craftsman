"""Relative paths inside a project, and confinement to the project root.

Rules (see docs/ARCHITECTURE.md, "Paths"):

* Paths stored anywhere (project.json, manifests, exports) are *relative*,
  POSIX-style (``notes/plan.md``), NFC-normalized, and never contain ``.`` or
  ``..`` components, empty components, backslashes, NUL, or a leading ``/`` or
  drive letter. :func:`normalize_rel` enforces this and raises ``UnsafePath``.
* Every filesystem access that is driven by a relative path goes through
  :func:`confine`, which normalizes the path *and* resolves symlinks, so a path
  (or a symlink inside the project) can never reach outside the root. Code that
  joins ``root / rel`` by hand is a bug, even when ``rel`` "came from us": it may
  have come from an export someone else produced.
* ``project.json`` and the ``.projkit/`` directory are reserved: they are
  machine-local bookkeeping and are never addressed as project files.
"""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

from .errors import UnsafePath

PROJECT_DOC = "project.json"
INTERNAL_DIR = ".projkit"
RESERVED_TOP_LEVEL = frozenset({PROJECT_DOC, INTERNAL_DIR})
_DRIVE = re.compile(r"^[A-Za-z]:")


def normalize_rel(rel: object) -> str:
    """Validate and normalize a project-relative path; raise ``UnsafePath`` if it is unsafe."""
    if not isinstance(rel, str):
        raise UnsafePath(f"path must be a string, got {type(rel).__name__}")
    if not rel:
        raise UnsafePath("empty path")
    if "\x00" in rel:
        raise UnsafePath("path contains NUL")
    if "\\" in rel:
        raise UnsafePath(f"backslash in path: {rel!r}")
    if rel.startswith("/") or _DRIVE.match(rel):
        raise UnsafePath(f"absolute path: {rel!r}")
    text = unicodedata.normalize("NFC", rel)
    parts = text.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise UnsafePath(f"bad path component in {rel!r}")
    if parts[0] in RESERVED_TOP_LEVEL:
        raise UnsafePath(f"reserved path: {rel!r}")
    return "/".join(parts)


def confine(root: Path | str, rel: str) -> Path:
    """Return ``root / rel`` after checking that it stays inside ``root``.

    Symlinks are resolved for the check, so a symlink that points outside the
    project is rejected just like ``../`` would be. The returned path is the
    unresolved ``root / rel`` (callers create parents / write through it).
    """
    clean = normalize_rel(rel)
    base = Path(root)
    candidate = base.joinpath(*clean.split("/"))
    real_root = os.path.realpath(base)
    real_candidate = os.path.realpath(candidate)
    try:
        common = os.path.commonpath([real_root, real_candidate])
    except ValueError as exc:  # different drives on Windows
        raise UnsafePath(f"path escapes project root: {rel!r}") from exc
    if common != real_root or real_candidate == real_root:
        raise UnsafePath(f"path escapes project root: {rel!r}")
    return candidate


def relative_to_root(root: Path | str, path: Path | str) -> str:
    """POSIX relative form of ``path`` below ``root`` (no symlink resolution)."""
    rel = Path(path).relative_to(Path(root)).as_posix()
    return unicodedata.normalize("NFC", rel)


def is_internal(rel: str) -> bool:
    """True for project.json and anything below ``.projkit/``."""
    first = rel.split("/", 1)[0]
    return first in RESERVED_TOP_LEVEL
