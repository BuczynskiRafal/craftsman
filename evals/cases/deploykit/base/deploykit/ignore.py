"""Exclude rules for building an artifact from a source tree.

Patterns follow a small subset of .gitignore:

- ``name`` matches a file or directory with that name at any depth;
- a pattern with a slash (``docs/build``) is anchored at the source root;
- a trailing slash (``cache/``) matches directories only;
- ``*``, ``?`` and ``[...]`` work as in fnmatch, but ``*`` does not cross a slash;
- a leading ``!`` re-includes what an earlier pattern excluded.
"""

import fnmatch
import re

ALWAYS_EXCLUDED = (".git/", ".hg/", "__pycache__/", ".deploykit/")


class Rule:
    def __init__(self, pattern):
        self.source = pattern
        self.negated = pattern.startswith("!")
        if self.negated:
            pattern = pattern[1:]
        self.dir_only = pattern.endswith("/")
        pattern = pattern.rstrip("/")
        self.anchored = "/" in pattern
        pattern = pattern.lstrip("/")
        self.regex = re.compile(_translate(pattern) + r"\Z")

    def matches(self, rel_path, is_dir):
        if self.dir_only and not is_dir:
            return False
        if self.anchored:
            return bool(self.regex.match(rel_path))
        name = rel_path.rsplit("/", 1)[-1]
        return bool(self.regex.match(name))


def _translate(pattern):
    parts = []
    for chunk in re.split(r"(\*)", pattern):
        if chunk == "*":
            parts.append("[^/]*")
        elif chunk:
            parts.append(fnmatch.translate(chunk)[4:-3])
    return "(?s:" + "".join(parts) + ")"


class IgnoreRules:
    """Ordered rules; the last matching rule decides."""

    def __init__(self, patterns=(), defaults=True):
        source = list(ALWAYS_EXCLUDED) if defaults else []
        source.extend(p.strip() for p in patterns if p and p.strip() and not p.startswith("#"))
        self.rules = [Rule(p) for p in source]

    def __call__(self, rel_path, is_dir):
        return self.ignored(rel_path, is_dir)

    def ignored(self, rel_path, is_dir):
        verdict = False
        for rule in self.rules:
            if rule.matches(rel_path, is_dir):
                verdict = not rule.negated
        return verdict

    @classmethod
    def from_file(cls, path):
        try:
            with open(path, encoding="utf-8") as fh:
                return cls(fh.read().splitlines())
        except FileNotFoundError:
            return cls()
