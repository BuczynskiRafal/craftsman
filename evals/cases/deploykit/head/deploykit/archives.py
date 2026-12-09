"""Artifact archives: deploying a prebuilt .tar, .tar.gz, .tgz or .zip instead of the source.

The archive is unpacked into the new release directory. ``strip_components`` drops that many
leading path components from every member (like tar --strip-components), for archives that
wrap everything in a top-level directory such as app-1.4.2/. Only regular files and
directories are supported; links and device files are refused.
"""

import os
import shutil
import stat
import tarfile
import zipfile
from dataclasses import dataclass

from .checksum import file_digest
from .errors import ArtifactError
from .paths import safe_join

SUFFIXES = (
    (".tar.gz", "tar"),
    (".tgz", "tar"),
    (".tar", "tar"),
    (".zip", "zip"),
)


@dataclass(frozen=True)
class ArchiveInfo:
    path: str
    kind: str
    digest: str
    files: int
    size: int


def detect_kind(path):
    """'tar' or 'zip' from the file name; ArtifactError for anything else."""
    lower = path.lower()
    for suffix, kind in SUFFIXES:
        if lower.endswith(suffix):
            return kind
    raise ArtifactError(f"unsupported artifact {os.path.basename(path)!r}: use .tar, .tar.gz, .tgz or .zip")


def _strip(name, count):
    """``name`` without its first ``count`` components; None when nothing is left."""
    if not count:
        return name
    parts = name.split("/")
    rest = parts[count:]
    if not rest or rest == [""]:
        return None
    return "/".join(rest)


def inspect(path, strip_components=0):
    """Check an archive and count its files without unpacking it (deploy and --dry-run).

    Every member name must stay inside the directory the archive is unpacked into, and every
    member must be a regular file or a directory; anything else raises ArtifactError. Files
    that ``strip_components`` strips away entirely are not counted, as extract() skips them.
    """
    kind = detect_kind(path)
    files = size = 0
    try:
        if kind == "tar":
            with tarfile.open(path, "r:*") as tf:
                for member in tf:
                    _check_name(path, member.name)
                    if not (member.isfile() or member.isdir()):
                        raise ArtifactError(f"{path}: member {member.name!r} is not a regular file or directory")
                    if member.isfile() and _strip(member.name, strip_components) is not None:
                        files += 1
                        size += member.size
        else:
            with zipfile.ZipFile(path) as zf:
                for info in zf.infolist():
                    _check_name(path, info.filename)
                    if info.is_dir():
                        continue
                    _check_zip_type(path, info)
                    if _strip(info.filename, strip_components) is not None:
                        files += 1
                        size += info.file_size
    except (OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
        raise ArtifactError(f"cannot read {path}: {exc}") from None
    return ArchiveInfo(path, kind, file_digest(path), files, size)


def _check_name(path, name):
    try:
        safe_join("release", name)
    except ValueError:
        raise ArtifactError(f"{path}: member {name!r} points outside the release") from None


def _check_zip_type(path, info):
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind and kind != stat.S_IFREG:
        raise ArtifactError(f"{path}: member {info.filename!r} is not a regular file or directory")


def extract(path, dest, strip_components=0):
    """Unpack the archive at ``path`` into the directory ``dest`` (created if needed).

    The archive must have passed inspect(). Returns the number of files written.
    """
    kind = detect_kind(path)
    try:
        os.makedirs(dest, exist_ok=True)
        if kind == "tar":
            return _extract_tar(path, dest, strip_components)
        return _extract_zip(path, dest, strip_components)
    except (OSError, tarfile.TarError, zipfile.BadZipFile, EOFError) as exc:
        raise ArtifactError(f"cannot unpack {path}: {exc}") from None


def _extract_tar(path, dest, strip_components):
    count = 0
    with tarfile.open(path, "r:*") as tf:
        for member in tf:
            name = _strip(member.name, strip_components)
            if name is None:
                continue
            target = os.path.join(dest, name)
            if member.isdir():
                os.makedirs(target, exist_ok=True)
                continue
            if not member.isfile():
                raise ArtifactError(f"{path}: member {member.name!r} is not a regular file or directory")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with tf.extractfile(member) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            os.chmod(target, member.mode & 0o755 | 0o600)
            count += 1
    return count


def _extract_zip(path, dest, strip_components):
    count = 0
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            name = _strip(info.filename, strip_components)
            if name is None:
                continue
            target = os.path.join(dest, name)
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            _check_zip_type(path, info)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            mode = (info.external_attr >> 16) & 0o755
            if mode:
                os.chmod(target, mode | 0o600)
            count += 1
    return count
