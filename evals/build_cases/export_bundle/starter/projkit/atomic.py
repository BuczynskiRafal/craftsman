"""Atomic file writes.

Every file projkit produces (project.json, notes, assets, exports) is written
through :func:`atomic_write` or :func:`atomic_writer`: data goes to a temporary
file in the destination directory, is flushed and fsynced, and is then moved
over the destination with ``os.replace``. Readers therefore see either the old
file or the complete new one, never a torn write, and if anything fails half
way the temporary file is removed and the destination is left exactly as it was
(including a previous version of the file, if there was one).
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path
from typing import BinaryIO, Iterator

DEFAULT_MODE = 0o644


@contextlib.contextmanager
def atomic_writer(path: Path | str, *, mode: int = DEFAULT_MODE) -> Iterator[BinaryIO]:
    """Context manager yielding a binary file; the destination appears only on success.

    Usable with anything that writes to a file object, e.g.
    ``with atomic_writer(dest) as fh: json_bytes_to(fh)``.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w+b") as fh:
            yield fh
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        raise
    _fsync_dir(target.parent)


def atomic_write(path: Path | str, data: bytes, *, mode: int = DEFAULT_MODE) -> None:
    """Write ``data`` to ``path`` atomically."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("atomic_write expects bytes")
    with atomic_writer(path, mode=mode) as fh:
        fh.write(bytes(data))


def _fsync_dir(directory: Path) -> None:
    if os.name != "posix":
        return
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)
