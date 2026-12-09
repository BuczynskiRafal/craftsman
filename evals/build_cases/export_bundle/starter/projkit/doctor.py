"""``projkit doctor``: local health checks for a project.

Reports problems a user should fix before sharing a project: secrets sitting in
settings (they are redacted on export, so the recipient will have to re-enter
them), symlinks that leave the project (exports refuse them), empty notes and
files the project layout does not know about.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import paths
from .errors import UnsafePath
from .project import CONTENT_DIRS, Project
from .redact import find_secrets


@dataclass
class DoctorReport:
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_project(project: Project) -> DoctorReport:
    report = DoctorReport()
    for dotted in find_secrets(project.settings):
        report.warnings.append(f"setting {dotted} holds a secret; it will be redacted on export")
    for rel in project.iter_files():
        try:
            paths.confine(project.root, rel)
        except UnsafePath:
            report.errors.append(f"{rel} points outside the project; exports will fail")
            continue
        if rel.startswith("notes/") and not project.read_text(rel).strip():
            report.warnings.append(f"{rel} is empty")
    for entry in sorted(os.listdir(project.root)):
        if entry not in CONTENT_DIRS and entry not in paths.RESERVED_TOP_LEVEL:
            report.warnings.append(f"{entry} is not part of the project layout and is ignored")
    return report
