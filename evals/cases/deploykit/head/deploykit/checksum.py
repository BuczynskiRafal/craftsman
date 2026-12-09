"""Content digests of files and trees.

A tree digest covers the relative path, the kind and the content of every entry, so renaming a
file or turning it into a symlink changes the digest even when the bytes are the same.
"""

import hashlib
import os

from .fsutil import list_files

CHUNK = 1 << 16


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_digest(root):
    """A sha256 over every file below ``root``, independent of walk order."""
    digest = hashlib.sha256()
    for rel in list_files(root):
        full = os.path.join(root, *rel.split("/"))
        digest.update(rel.encode("utf-8") + b"\0")
        if os.path.islink(full):
            digest.update(b"L" + os.readlink(full).encode("utf-8"))
        else:
            digest.update(b"F" + file_digest(full).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def short(digest, length=12):
    return digest[:length]
