"""``projkit verify``: check an artifact without importing it.

Supported artifacts (detected by content, not by file extension):

* JSON exports (``exporters.export_json``): ``{"manifest": ..., "contents": ...}``.
* Bundles: a zip archive with ``manifest.json`` (kind ``bundle``) at the root and
  each project file stored as ``files/<path>``. Bundles are what projkit cloud's
  "Download project" button produces, so users run ``projkit verify`` on them
  before importing. ``manifest.json`` must be the *first* member: the cloud's
  upload endpoint and the mobile app read the archive as a stream and decide
  from the manifest alone whether to accept it (schema, size, file list) before
  the rest has arrived. Directory entries (``files/notes/``) may appear and are
  ignored.

A report lists every problem found; ``ok`` is true when there are none.
"""

from __future__ import annotations

import hashlib
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ManifestError, ProjkitError
from .exporters import decode_content
from .jsonio import load_path, loads
from .manifest import validate_manifest

BUNDLE_MANIFEST = "manifest.json"
BUNDLE_FILES_PREFIX = "files/"


@dataclass
class VerifyReport:
    path: str
    kind: str = "unknown"
    files: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _check(report: VerifyReport, entry: dict, data: bytes) -> None:
    if len(data) != entry["size"]:
        report.problems.append(f"{entry['path']}: size {len(data)} != {entry['size']}")
    elif hashlib.sha256(data).hexdigest() != entry["sha256"]:
        report.problems.append(f"{entry['path']}: sha256 mismatch")


def verify_bundle(path: Path, report: VerifyReport) -> None:
    report.kind = "bundle"
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if BUNDLE_MANIFEST not in names:
                report.problems.append("manifest.json missing")
                return
            if names[0] != BUNDLE_MANIFEST:
                report.problems.append("manifest.json is not the first archive member")
            manifest = validate_manifest(loads(zf.read(BUNDLE_MANIFEST), what="manifest.json"), kind="bundle")
            expected = {BUNDLE_MANIFEST}
            for entry in manifest["files"]:
                member = BUNDLE_FILES_PREFIX + entry["path"]
                expected.add(member)
                if member not in names:
                    report.problems.append(f"{entry['path']}: missing from archive")
                    continue
                _check(report, entry, zf.read(member))
            for name in names:
                if name not in expected and not name.endswith("/"):
                    report.problems.append(f"unexpected archive member: {name}")
            if len(names) != len(set(names)):
                report.problems.append("duplicate archive members")
            report.files = len(manifest["files"])
    except zipfile.BadZipFile as exc:
        report.problems.append(f"corrupt zip: {exc}")
    except ManifestError as exc:
        report.problems.append(str(exc))


def verify_json_export(path: Path, report: VerifyReport) -> None:
    report.kind = "json-export"
    try:
        doc = load_path(path, what="JSON export")
        if not isinstance(doc, dict):
            raise ManifestError("JSON export must be an object")
        manifest = validate_manifest(doc.get("manifest"), kind="json-export")
        contents = doc.get("contents") or {}
        for entry in manifest["files"]:
            if entry["path"] not in contents:
                report.problems.append(f"{entry['path']}: content missing")
                continue
            _check(report, entry, decode_content(contents[entry["path"]]))
        extra = set(contents) - {e["path"] for e in manifest["files"]}
        report.problems.extend(f"unexpected content: {p}" for p in sorted(extra))
        report.files = len(manifest["files"])
    except ProjkitError as exc:
        report.problems.append(str(exc))


def verify_artifact(path: Path | str) -> VerifyReport:
    path = Path(path)
    report = VerifyReport(str(path))
    if not path.is_file():
        report.problems.append("not a file")
        return report
    if zipfile.is_zipfile(path):
        verify_bundle(path, report)
    else:
        verify_json_export(path, report)
    return report
