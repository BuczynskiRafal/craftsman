"""Directory layout of a target and the path helpers everyone uses.

Layout knows where everything of a target lives; safe_join() joins untrusted parts below a
base directory.
"""

import os
import re

from .errors import ReleaseError

RELEASE_ID_RE = re.compile(r"^[0-9]{14}$")

RELEASES = "releases"
CURRENT = "current"
SHARED = "shared"
LOGS = "logs"
STAGING = ".staging"
LOCK = ".deploy.lock"
LOG_FILE = "deploy.log"


def safe_join(base, *parts):
    """Join ``parts`` below ``base`` and refuse anything that would leave it.

    Absolute parts, '..' components that climb above ``base`` and empty results are
    rejected with ValueError. The check is lexical; it does not resolve symlinks.
    """
    base = os.path.abspath(base)
    joined = base
    for part in parts:
        if not part:
            continue
        if os.path.isabs(part) or (len(part) > 1 and part[1] == ":"):
            raise ValueError(f"absolute path not allowed: {part!r}")
        joined = os.path.join(joined, part)
    normal = os.path.normpath(joined)
    if normal != base and not normal.startswith(base + os.sep):
        raise ValueError(f"path escapes {base}: {os.path.join(*parts) if parts else ''!r}")
    return normal


def is_release_id(text):
    return bool(RELEASE_ID_RE.match(text or ""))


class Layout:
    """Where everything of one target lives.

    Staging lives under the root on purpose: os.replace() from .staging/ into releases/
    never crosses a filesystem, so a release appears in one step.
    """

    def __init__(self, root):
        self.root = os.path.abspath(root)

    def __repr__(self):
        return f"Layout({self.root!r})"

    def __eq__(self, other):
        return isinstance(other, Layout) and other.root == self.root

    def __hash__(self):
        return hash(self.root)

    @property
    def releases_dir(self):
        return os.path.join(self.root, RELEASES)

    @property
    def current_link(self):
        return os.path.join(self.root, CURRENT)

    @property
    def shared_dir(self):
        return os.path.join(self.root, SHARED)

    @property
    def logs_dir(self):
        return os.path.join(self.root, LOGS)

    @property
    def log_file(self):
        return os.path.join(self.root, LOGS, LOG_FILE)

    @property
    def staging_dir(self):
        return os.path.join(self.root, STAGING)

    @property
    def lock_path(self):
        return os.path.join(self.root, LOCK)

    def release_path(self, release_id):
        """The directory of a release; ReleaseError for something that is not a release id."""
        if not is_release_id(release_id):
            raise ReleaseError(f"not a release id: {release_id!r}")
        return os.path.join(self.releases_dir, release_id)

    def shared_path(self, name):
        try:
            return safe_join(self.shared_dir, name)
        except ValueError as exc:
            raise ReleaseError(str(exc)) from None

    def ensure(self):
        """Create the fixed directories of the layout (idempotent)."""
        for path in (self.releases_dir, self.shared_dir, self.logs_dir, self.staging_dir):
            os.makedirs(path, exist_ok=True)
        return self
