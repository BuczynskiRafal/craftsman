"""Full-text search over notes.

Search works on the editor view (``Note.text``): line numbers are the same for
LF and CRLF files, and matching is casefolded and NFC-normalized on both sides.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from .errors import ValidationError
from .project import Project


@dataclass(frozen=True)
class Hit:
    path: str
    line: int
    text: str


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def search(project: Project, query: str, *, limit: int = 100) -> list[Hit]:
    if not isinstance(query, str) or not query.strip():
        raise ValidationError("query must be a non-empty string")
    if limit <= 0:
        raise ValidationError("limit must be positive")
    needle = _fold(query.strip())
    hits: list[Hit] = []
    for note in project.notes():
        for number, line in enumerate(note.text.split("\n"), 1):
            if needle in _fold(line):
                hits.append(Hit(note.path, number, line))
                if len(hits) >= limit:
                    return hits
    return hits
