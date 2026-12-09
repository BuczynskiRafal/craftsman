"""Exception hierarchy.

Every public function in projkit raises a subclass of :class:`ProjkitError` for
anything the caller did wrong or any bad input it handed us (a corrupt export,
an unsafe path, a malformed manifest). Library code never lets ``KeyError``,
``json.JSONDecodeError`` or ``zipfile.BadZipFile`` escape to callers: wrap them
with ``raise ProjkitError(...) from exc`` so the CLI can print one clean line.
"""

from __future__ import annotations


class ProjkitError(Exception):
    """Base class for all projkit errors."""


class ValidationError(ProjkitError):
    """Input failed validation (bad name, bad setting, bad argument)."""


class UnsafePath(ValidationError):
    """A relative path would escape the project root or names a reserved entry."""


class NotFound(ProjkitError):
    """A project, file or other record does not exist."""


class Conflict(ProjkitError):
    """The operation clashes with existing state (e.g. a file already exists)."""


class ManifestError(ProjkitError):
    """A manifest or project document is missing, malformed or from an unsupported schema."""


class LockTimeout(ProjkitError):
    """A lock is held by somebody else and is not stale yet."""
