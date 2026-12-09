"""Filesystem helpers.

The atomic_* writers go through a temporary file in the same directory and a rename, so a
reader sees either the old content or the new one, never a truncated file.
"""

import json
import os
import shutil
import tempfile


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def atomic_write_text(path, text, mode=0o644):
    """Write ``text`` to ``path`` through a temporary file in the same directory."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def atomic_write_json(path, data):
    """Serialize first, then write atomically: a serialization error leaves ``path`` alone."""
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    atomic_write_text(path, text)


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def update_json(path, **changes):
    """Set ``changes`` in the JSON object stored at ``path``; return the updated object.

    The file must exist (FileNotFoundError otherwise); it keeps its inode and permissions.
    """
    with open(path, "r+", encoding="utf-8") as fh:
        data = json.load(fh)
        data.update(changes)
        fh.seek(0)
        json.dump(data, fh, indent=2, sort_keys=True)
        fh.write("\n")
        fh.truncate()
    return data


def atomic_symlink(target, link):
    """Point ``link`` at ``target``, replacing an existing link in one rename."""
    directory = os.path.dirname(os.path.abspath(link))
    tmp = os.path.join(directory, f".tmp-link-{os.getpid()}-{os.path.basename(link)}")
    if os.path.lexists(tmp):
        os.unlink(tmp)
    os.symlink(target, tmp)
    try:
        os.replace(tmp, link)
    except BaseException:
        os.unlink(tmp)
        raise


def copy_tree(src, dst, ignore=None):
    """Copy the regular files and directories of ``src`` into ``dst``.

    ``ignore`` is an optional callable ``ignore(relative_posix_path, is_dir) -> bool``.
    Symlinks inside ``src`` are copied as symlinks. Returns the number of files copied.
    """
    count = 0
    os.makedirs(dst, exist_ok=True)
    for dirpath, dirnames, filenames in os.walk(src):
        rel_dir = os.path.relpath(dirpath, src)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
        kept = []
        for name in sorted(dirnames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if ignore is not None and ignore(rel, True):
                continue
            source = os.path.join(dirpath, name)
            target = os.path.join(dst, *rel.split("/"))
            if os.path.islink(source):
                os.symlink(os.readlink(source), target)
                continue
            os.makedirs(target, exist_ok=True)
            kept.append(name)
        dirnames[:] = kept
        for name in sorted(filenames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if ignore is not None and ignore(rel, False):
                continue
            source = os.path.join(dirpath, name)
            target = os.path.join(dst, *rel.split("/"))
            if os.path.islink(source):
                os.symlink(os.readlink(source), target)
            else:
                shutil.copy2(source, target)
            count += 1
    return count


def remove_tree(path):
    """Remove a directory tree or a single file/link; a missing path is not an error."""
    if os.path.islink(path) or os.path.isfile(path):
        os.unlink(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


def tree_size(path):
    """Total size in bytes of the regular files below ``path`` (links are not followed)."""
    total = 0
    for dirpath, _dirnames, filenames in os.walk(path):
        for name in filenames:
            full = os.path.join(dirpath, name)
            if not os.path.islink(full):
                total += os.path.getsize(full)
    return total


def list_files(path):
    """Sorted relative POSIX paths of the files (and file symlinks) below ``path``."""
    found = []
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames.sort()
        rel_dir = os.path.relpath(dirpath, path)
        for name in filenames:
            rel = name if rel_dir == "." else os.path.join(rel_dir, name)
            found.append(rel.replace(os.sep, "/"))
    return sorted(found)
