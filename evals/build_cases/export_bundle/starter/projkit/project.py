"""A single project on disk.

Layout of a project directory (the directory name is the project id)::

    p-0123456789ab/
        project.json      project document (see manifest.py), machine-local
        notes/            text notes (Markdown), any depth
        assets/           binary attachments, any depth
        .projkit/         machine-local state: lock file, caches. Never copied.

"Project files" are everything below ``notes/`` and ``assets/``, addressed by
their relative path (``notes/plan.md``, ``assets/img/logo.png``); see
:meth:`Project.iter_files`. All access by relative path goes through
``paths.confine`` and all writes through ``atomic.atomic_write``.

Text and bytes
--------------
:meth:`Project.read_text` and :attr:`Note.text` are the *editor view*: the BOM
is dropped and CRLF / CR line endings are normalized to ``\\n`` so that search,
rendering and diffs behave the same for files created on Windows. They are not
the file's content. Anything that copies or fingerprints files (exports,
checksums, sync) must use :meth:`Project.read_bytes`, which returns the exact
bytes on disk.
"""

from __future__ import annotations

import copy
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import paths
from .atomic import atomic_write
from .clock import Clock, isoformat
from .errors import Conflict, NotFound, ValidationError
from .jsonio import dump_bytes, load_path
from .locks import FileLock
from .manifest import SCHEMA_VERSION, upgrade_project_doc
from .normalize import normalize_name

NOTES_DIR = "notes"
ASSETS_DIR = "assets"
CONTENT_DIRS = (NOTES_DIR, ASSETS_DIR)
NOTE_SUFFIX = ".md"


@dataclass(frozen=True)
class Note:
    path: str
    name: str
    title: str
    text: str


@dataclass(frozen=True)
class Asset:
    path: str
    name: str
    size: int


@dataclass(frozen=True)
class FileInfo:
    path: str
    size: int
    sha256: str


def editor_text(data: bytes) -> str:
    """Bytes -> editor view (BOM dropped, newlines normalized)."""
    text = data.decode("utf-8", errors="replace")
    if text.startswith("﻿"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def note_title(name: str, text: str) -> str:
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip() or name
        if stripped:
            break
    stem = name.rsplit("/", 1)[-1]
    return stem[: -len(NOTE_SUFFIX)] if stem.endswith(NOTE_SUFFIX) else stem


class Project:
    def __init__(self, root: Path | str, doc: dict[str, Any], *, clock: Clock) -> None:
        self.root = Path(root)
        self._doc = doc
        self.clock = clock

    # -- lifecycle -----------------------------------------------------------------

    @classmethod
    def initialize(
        cls,
        root: Path | str,
        *,
        project_id: str,
        name: str,
        clock: Clock,
        settings: dict[str, Any] | None = None,
    ) -> "Project":
        """Create the project directory structure and its project.json."""
        root = Path(root)
        if (root / paths.PROJECT_DOC).exists():
            raise Conflict(f"project already exists at {root}")
        if settings is not None and not isinstance(settings, dict):
            raise ValidationError("settings must be a dict")
        now = isoformat(clock.now())
        doc = {
            "schema_version": SCHEMA_VERSION,
            "id": project_id,
            "name": normalize_name(name, what="project name"),
            "created_at": now,
            "updated_at": now,
            "settings": copy.deepcopy(settings or {}),
        }
        for sub in CONTENT_DIRS:
            (root / sub).mkdir(parents=True, exist_ok=True)
        (root / paths.INTERNAL_DIR).mkdir(parents=True, exist_ok=True)
        atomic_write(root / paths.PROJECT_DOC, dump_bytes(doc))
        return cls(root, doc, clock=clock)

    @classmethod
    def load(cls, root: Path | str, *, clock: Clock) -> "Project":
        root = Path(root)
        if not (root / paths.PROJECT_DOC).is_file():
            raise NotFound(f"no project at {root}")
        doc = upgrade_project_doc(load_path(root / paths.PROJECT_DOC, what="project.json"))
        return cls(root, doc, clock=clock)

    def reload(self) -> None:
        self._doc = upgrade_project_doc(load_path(self.root / paths.PROJECT_DOC, what="project.json"))

    # -- metadata ------------------------------------------------------------------

    @property
    def id(self) -> str:
        return self._doc["id"]

    @property
    def name(self) -> str:
        return self._doc["name"]

    @property
    def created_at(self) -> str:
        return self._doc["created_at"]

    @property
    def updated_at(self) -> str:
        return self._doc["updated_at"]

    @property
    def settings(self) -> dict[str, Any]:
        """A deep copy of the raw settings (secrets and the machine-local block included; see redact.py)."""
        return copy.deepcopy(self._doc["settings"])

    def document(self) -> dict[str, Any]:
        """A deep copy of project.json (raw settings included)."""
        return copy.deepcopy(self._doc)

    def rename(self, name: str) -> None:
        with self.lock():
            self._doc["name"] = normalize_name(name, what="project name")
            self._save()

    def update_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Merge top-level keys of ``changes`` into the settings; ``None`` deletes a key."""
        if not isinstance(changes, dict):
            raise ValidationError("settings changes must be a dict")
        with self.lock():
            settings = self._doc["settings"]
            for key, value in changes.items():
                if not isinstance(key, str) or not key:
                    raise ValidationError(f"bad settings key: {key!r}")
                if value is None:
                    settings.pop(key, None)
                else:
                    settings[key] = copy.deepcopy(value)
            self._save()
        return self.settings

    # -- files ---------------------------------------------------------------------

    def write_note(self, name: str, text: str) -> str:
        """Create or replace ``notes/<name>``; returns the project-relative path.

        ``.md`` is appended when ``name`` has no suffix. The text is stored as
        UTF-8 exactly as given (line endings are not touched).
        """
        if not isinstance(text, str):
            raise ValidationError("note text must be a string")
        clean = paths.normalize_rel(name)
        if "." not in clean.rsplit("/", 1)[-1]:
            clean += NOTE_SUFFIX
        return self._write(f"{NOTES_DIR}/{clean}", text.encode("utf-8"))

    def add_asset(self, name: str, data: bytes) -> str:
        """Create or replace ``assets/<name>``; returns the project-relative path."""
        if not isinstance(data, (bytes, bytearray)):
            raise ValidationError("asset data must be bytes")
        clean = paths.normalize_rel(name)
        return self._write(f"{ASSETS_DIR}/{clean}", bytes(data))

    def _write(self, rel: str, data: bytes) -> str:
        with self.lock():
            target = paths.confine(self.root, rel)
            atomic_write(target, data)
            self._save()
        return rel

    def delete_file(self, rel: str) -> None:
        with self.lock():
            target = self._existing(rel)
            target.unlink()
            self._save()

    def read_bytes(self, rel: str) -> bytes:
        """Exact content of a project file."""
        return self._existing(rel).read_bytes()

    def read_text(self, rel: str) -> str:
        """Editor view of a project file (see module docstring)."""
        return editor_text(self.read_bytes(rel))

    def file_info(self, rel: str) -> FileInfo:
        data = self.read_bytes(rel)
        return FileInfo(paths.normalize_rel(rel), len(data), hashlib.sha256(data).hexdigest())

    def exists(self, rel: str) -> bool:
        try:
            self._existing(rel)
        except NotFound:
            return False
        return True

    def iter_files(self) -> list[str]:
        """Sorted relative paths of all project files (notes and assets)."""
        found: list[str] = []
        for sub in CONTENT_DIRS:
            base = self.root / sub
            if not base.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames.sort()
                for filename in filenames:
                    found.append(paths.relative_to_root(self.root, Path(dirpath) / filename))
        return sorted(found)

    def notes(self) -> list[Note]:
        out = []
        for rel in self.iter_files():
            if not rel.startswith(NOTES_DIR + "/"):
                continue
            name = rel[len(NOTES_DIR) + 1 :]
            text = self.read_text(rel)
            out.append(Note(rel, name, note_title(name, text), text))
        return out

    def assets(self) -> list[Asset]:
        out = []
        for rel in self.iter_files():
            if rel.startswith(ASSETS_DIR + "/"):
                out.append(Asset(rel, rel[len(ASSETS_DIR) + 1 :], self._existing(rel).stat().st_size))
        return out

    def _existing(self, rel: str) -> Path:
        target = paths.confine(self.root, rel)
        if rel.split("/", 1)[0] not in CONTENT_DIRS:
            raise NotFound(f"not a project file: {rel}")
        if not target.is_file():
            raise NotFound(f"no such file: {rel}")
        return target

    # -- internals -----------------------------------------------------------------

    def lock(self) -> FileLock:
        return FileLock(self.root / paths.INTERNAL_DIR / "lock", clock=self.clock, owner=f"project {self.id}")

    def _save(self) -> None:
        self._doc["updated_at"] = isoformat(self.clock.now())
        atomic_write(self.root / paths.PROJECT_DOC, dump_bytes(self._doc))

    def __repr__(self) -> str:
        return f"Project(id={self.id!r}, name={self.name!r})"
