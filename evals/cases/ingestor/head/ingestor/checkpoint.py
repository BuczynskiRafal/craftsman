"""Checkpoints for resumable runs.

A long run can save a checkpoint every N written records. A checkpoint says how far the run got:

- ``offset`` is the number of input records that were fully processed (written, rejected, filtered
  or dropped) when the checkpoint was saved;
- ``written`` is the number of records in the output file at that moment;
- ``rejected`` is the number of records in the rejects file at that moment;
- ``output_bytes`` and ``rejects_bytes`` are the sizes of the output and rejects files then.

``ingestor run CONFIG --resume`` cuts the output and rejects files back to the sizes in the
checkpoint (whatever a stopped run wrote after its last checkpoint is written again), skips the
first ``offset`` input records and appends to both files. A run that finishes removes its
checkpoint.
"""

from __future__ import annotations

import contextlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from .errors import ConfigError
from .fsutil import atomic_write_text

VERSION = 1


@dataclass(frozen=True)
class Checkpoint:
    input_path: str
    offset: int
    written: int
    rejected: int = 0
    output_bytes: int = 0
    rejects_bytes: int = 0

    def to_dict(self) -> dict:
        return {"version": VERSION, **asdict(self)}

    @classmethod
    def from_dict(cls, data: object) -> "Checkpoint":
        if not isinstance(data, dict) or data.get("version") != VERSION:
            raise ConfigError("unsupported checkpoint format")
        try:
            checkpoint = cls(
                input_path=str(data["input_path"]),
                offset=int(data["offset"]),
                written=int(data["written"]),
                rejected=int(data.get("rejected", 0)),
                output_bytes=int(data["output_bytes"]),
                rejects_bytes=int(data.get("rejects_bytes", 0)),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ConfigError(f"invalid checkpoint: {exc}") from None
        if min(checkpoint.offset, checkpoint.written, checkpoint.rejected,
               checkpoint.output_bytes, checkpoint.rejects_bytes) < 0:
            raise ConfigError("invalid checkpoint: negative counter")
        return checkpoint


def load_checkpoint(path: str | Path) -> Checkpoint | None:
    """Return the checkpoint stored at ``path`` or ``None`` when there is none.

    A file that exists but cannot be read or parsed raises :class:`ConfigError`: resuming from a
    wrong position would duplicate or lose records.
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ConfigError(f"cannot read checkpoint {path}: {exc.strerror or exc}") from None
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ConfigError(f"checkpoint {path} is not valid JSON: {exc}") from None
    return Checkpoint.from_dict(data)


def save_checkpoint(path: str | Path, checkpoint: Checkpoint) -> None:
    """Store ``checkpoint`` at ``path`` (atomically)."""
    atomic_write_text(path, json.dumps(checkpoint.to_dict(), sort_keys=True) + "\n")


def clear_checkpoint(path: str | Path) -> None:
    """Remove the checkpoint at ``path`` if there is one."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)


def check_matches(checkpoint: Checkpoint, input_path: str | Path) -> None:
    """Raise :class:`ConfigError` when ``checkpoint`` belongs to another input file."""
    if Path(checkpoint.input_path) != Path(input_path):
        raise ConfigError(
            f"the checkpoint belongs to {checkpoint.input_path}, not {input_path}; "
            "remove it to start over"
        )


def restore_size(path: str | Path, size: int) -> None:
    """Cut the file at ``path`` back to ``size`` bytes, the size a checkpoint recorded.

    A stopped run may have written records (or part of one) after its last checkpoint; resuming
    writes them again, so they are dropped first. A file shorter than ``size`` raises
    :class:`ConfigError`: it was changed after the checkpoint and resuming would lose records.
    """
    path = Path(path)
    try:
        current = path.stat().st_size
    except FileNotFoundError:
        current = 0
    if current < size:
        raise ConfigError(
            f"{path} has {current} bytes but the checkpoint expects {size}; remove the checkpoint "
            "to start over"
        )
    if current > size:
        os.truncate(path, size)
