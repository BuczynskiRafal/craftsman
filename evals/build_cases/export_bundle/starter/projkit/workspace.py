"""A workspace: a directory holding projects.

Layout::

    <workspace>/
        p-0123456789ab/     one directory per project (see project.py)
        .projkit/
            lock            workspace lock (structure changes)
            audit.jsonl     audit log (see audit.py)
            staging/        half-built projects (imports); never listed

Projects appear atomically. Anything that creates a project from external data
(importers) builds it inside a staging directory obtained from
:meth:`Workspace.begin_staging` and then calls :meth:`Workspace.commit_staged`,
which renames it into place under the workspace lock. If the import fails, call
:meth:`Workspace.abort_staging`: :meth:`list_projects` never shows a half-built
project, and a failed import leaves the workspace exactly as it was.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from . import paths
from .audit import AuditLog
from .clock import Clock, SystemClock
from .errors import Conflict, NotFound
from .ids import IdFactory, check_project_id, new_project_id
from .locks import FileLock
from .normalize import name_key
from .project import Project


class Workspace:
    def __init__(self, root: Path | str, *, clock: Clock | None = None, id_factory: IdFactory | None = None) -> None:
        self.root = Path(root)
        self.clock: Clock = clock or SystemClock()
        self._id_factory = id_factory or new_project_id
        self.root.mkdir(parents=True, exist_ok=True)
        self.internal = self.root / paths.INTERNAL_DIR
        self.internal.mkdir(exist_ok=True)
        self.audit = AuditLog(self.internal / "audit.jsonl", clock=self.clock)

    def lock(self) -> FileLock:
        return FileLock(self.internal / "lock", clock=self.clock, owner="workspace")

    # -- projects ------------------------------------------------------------------

    def new_project_id(self) -> str:
        for _ in range(100):
            candidate = check_project_id(self._id_factory())
            if not (self.root / candidate).exists():
                return candidate
        raise Conflict("could not allocate a free project id")

    def create_project(self, name: str, *, settings: dict[str, Any] | None = None) -> Project:
        with self.lock():
            project_id = self.new_project_id()
            project = Project.initialize(
                self.root / project_id, project_id=project_id, name=name, clock=self.clock, settings=settings
            )
        self.audit.record("project.create", project_id=project.id, name=project.name)
        return project

    def open_project(self, project_id: str) -> Project:
        try:
            check_project_id(project_id)
        except Exception as exc:
            raise NotFound(f"no such project: {project_id!r}") from exc
        root = self.root / project_id
        if not (root / paths.PROJECT_DOC).is_file():
            raise NotFound(f"no such project: {project_id}")
        return Project.load(root, clock=self.clock)

    def list_projects(self) -> list[Project]:
        found = []
        for entry in sorted(self.root.iterdir()):
            if entry.name.startswith(".") or not entry.is_dir():
                continue
            if not (entry / paths.PROJECT_DOC).is_file():
                continue
            found.append(Project.load(entry, clock=self.clock))
        return sorted(found, key=lambda p: (name_key(p.name), p.id))

    def find_by_name(self, name: str) -> list[Project]:
        key = name_key(name)
        return [p for p in self.list_projects() if name_key(p.name) == key]

    def delete_project(self, project_id: str) -> None:
        project = self.open_project(project_id)
        with self.lock():
            shutil.rmtree(project.root)
        self.audit.record("project.delete", project_id=project_id, name=project.name)

    # -- staging -------------------------------------------------------------------

    def begin_staging(self) -> Path:
        """A fresh, private directory to build a project in."""
        base = self.internal / "staging"
        base.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix="stage-", dir=base))

    def commit_staged(self, staging: Path | str, project_id: str) -> Project:
        """Move a fully built project from ``staging`` into the workspace."""
        staging = Path(staging)
        check_project_id(project_id)
        Project.load(staging, clock=self.clock)  # must be a complete project
        with self.lock():
            target = self.root / project_id
            if target.exists():
                raise Conflict(f"project {project_id} already exists")
            os.replace(staging, target)
        return Project.load(target, clock=self.clock)

    def abort_staging(self, staging: Path | str) -> None:
        with contextlib.suppress(FileNotFoundError):
            shutil.rmtree(staging)
