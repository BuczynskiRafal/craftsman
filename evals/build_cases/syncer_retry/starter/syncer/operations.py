"""Sync operations.

Each operation is one logical request against the server. Operations are plain frozen values:
``apply(session, timeout_s)`` performs the request on a session it is given and returns an
``OpResult``; acquiring/releasing sessions, timing and logging are the client's job.

``idempotent`` says whether sending the request twice has the same effect as sending it once.
It is what decides whether the request may be sent again after an error whose outcome is
unknown (``errors.TransportError.outcome_unknown``):

=========  ==========  ==================================================================
operation  idempotent  why
=========  ==========  ==================================================================
upload     yes         full-content PUT; repeating it stores the same bytes
download   yes         read only
delete     yes         deleting a missing path succeeds on the server
stat       yes         read only
rename     no          after a lost answer the source may already be gone (or the target
                       taken), so a second attempt fails or renames something else
append     no          a second attempt appends the bytes again
=========  ==========  ==================================================================

Incident #212: a support script re-ran a failed batch that contained an ``append`` whose answer
had been lost; customers' log files got duplicated chunks. That is why the flag exists and why the
planner only emits idempotent operations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from .errors import ValidationError
from .paths import normalize_remote_path
from .transport import RemoteStat, Session


@dataclass(frozen=True)
class OpResult:
    op: str
    path: str
    version: int | None = None
    data: bytes | None = None
    size: int | None = None
    stat: RemoteStat | None = None
    bytes_up: int = 0
    bytes_down: int = 0


class Operation:
    name: ClassVar[str] = "operation"
    idempotent: ClassVar[bool] = False
    path: str

    def apply(self, session: Session, timeout_s: float) -> OpResult:  # pragma: no cover - interface
        raise NotImplementedError

    def describe(self) -> str:
        return f"{self.name} {self.path}"


def _require_bytes(data: object) -> bytes:
    if not isinstance(data, (bytes, bytearray)):
        raise ValidationError(f"data must be bytes, got {type(data).__name__}")
    return bytes(data)


@dataclass(frozen=True)
class Upload(Operation):
    path: str
    data: bytes = field(repr=False)
    name: ClassVar[str] = "upload"
    idempotent: ClassVar[bool] = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_remote_path(self.path))
        object.__setattr__(self, "data", _require_bytes(self.data))

    def apply(self, session: Session, timeout_s: float) -> OpResult:
        version = session.put(self.path, self.data, timeout_s=timeout_s)
        return OpResult(self.name, self.path, version=version, size=len(self.data), bytes_up=len(self.data))


@dataclass(frozen=True)
class Download(Operation):
    path: str
    name: ClassVar[str] = "download"
    idempotent: ClassVar[bool] = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_remote_path(self.path))

    def apply(self, session: Session, timeout_s: float) -> OpResult:
        data = session.get(self.path, timeout_s=timeout_s)
        return OpResult(self.name, self.path, data=data, size=len(data), bytes_down=len(data))


@dataclass(frozen=True)
class Delete(Operation):
    path: str
    name: ClassVar[str] = "delete"
    idempotent: ClassVar[bool] = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_remote_path(self.path))
        if self.path == "/":
            raise ValidationError("refusing to delete the root")

    def apply(self, session: Session, timeout_s: float) -> OpResult:
        session.delete(self.path, timeout_s=timeout_s)
        return OpResult(self.name, self.path)


@dataclass(frozen=True)
class Stat(Operation):
    path: str
    name: ClassVar[str] = "stat"
    idempotent: ClassVar[bool] = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_remote_path(self.path))

    def apply(self, session: Session, timeout_s: float) -> OpResult:
        st = session.stat(self.path, timeout_s=timeout_s)
        return OpResult(self.name, self.path, version=st.version, size=st.size, stat=st)


@dataclass(frozen=True)
class Rename(Operation):
    path: str
    target: str
    name: ClassVar[str] = "rename"
    idempotent: ClassVar[bool] = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_remote_path(self.path))
        object.__setattr__(self, "target", normalize_remote_path(self.target))
        if self.path == self.target:
            raise ValidationError("rename source and target are the same")
        if self.path == "/" or self.target == "/":
            raise ValidationError("cannot rename the root")

    def apply(self, session: Session, timeout_s: float) -> OpResult:
        version = session.move(self.path, self.target, timeout_s=timeout_s)
        return OpResult(self.name, self.path, version=version)

    def describe(self) -> str:
        return f"rename {self.path} -> {self.target}"


@dataclass(frozen=True)
class Append(Operation):
    path: str
    data: bytes = field(repr=False)
    name: ClassVar[str] = "append"
    idempotent: ClassVar[bool] = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_remote_path(self.path))
        object.__setattr__(self, "data", _require_bytes(self.data))
        if not self.data:
            raise ValidationError("nothing to append")

    def apply(self, session: Session, timeout_s: float) -> OpResult:
        size = session.append(self.path, self.data, timeout_s=timeout_s)
        return OpResult(self.name, self.path, size=size, bytes_up=len(self.data))


OPERATION_TYPES: dict[str, type[Operation]] = {
    cls.name: cls for cls in (Upload, Download, Delete, Stat, Rename, Append)
}
