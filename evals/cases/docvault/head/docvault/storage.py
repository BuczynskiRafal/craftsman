"""Content-addressed blob storage on the local file system.

Blobs are stored under ``root/<first two hex digits>/<sha256>``; writing the same content twice
stores it once. Any path built from something that is not a constant must go through
:func:`safe_join`.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from typing import Iterator

from .errors import BadRequest, NotFound

_KEY = re.compile(r"^[0-9a-f]{64}$")


def safe_join(root: str, *parts: str) -> str:
    """``root`` joined with ``parts``; raise BadRequest if the result is not inside ``root``."""
    root_real = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root_real, *parts))
    if path != root_real and not path.startswith(root_real + os.sep):
        raise BadRequest("path escapes its root")
    return path


class BlobStore:
    def __init__(self, root: str) -> None:
        self.root = root
        os.makedirs(root, exist_ok=True)

    def path_for(self, key: str) -> str:
        if not _KEY.match(key or ""):
            raise BadRequest(f"not a blob key: {key!r}")
        return os.path.join(self.root, key[:2], key)

    def put(self, data: bytes) -> str:
        key = hashlib.sha256(data).hexdigest()
        path = self.path_for(key)
        if os.path.exists(path):
            return key
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        return key

    def read(self, key: str) -> bytes:
        try:
            with open(self.path_for(key), "rb") as handle:
                return handle.read()
        except FileNotFoundError:
            raise NotFound(f"blob {key} is missing") from None

    def exists(self, key: str) -> bool:
        return os.path.exists(self.path_for(key))

    def delete(self, key: str) -> bool:
        try:
            os.unlink(self.path_for(key))
        except FileNotFoundError:
            return False
        return True

    def iter_keys(self) -> Iterator[str]:
        for prefix in sorted(os.listdir(self.root)):
            folder = os.path.join(self.root, prefix)
            if len(prefix) != 2 or not os.path.isdir(folder):
                continue
            for name in sorted(os.listdir(folder)):
                if _KEY.match(name):
                    yield name
