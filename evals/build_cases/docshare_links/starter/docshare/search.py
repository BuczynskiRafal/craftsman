"""Per-workspace full-text index over document titles and current content.

The index is a cache of the store: document mutators call ``index_document`` /
``remove_document`` after committing. It never decides visibility - the service
filters every hit through ``permissions.can(..., READ, document_id=...)``.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from .normalize import fold

_TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset({"a", "an", "and", "the", "of", "to", "in", "on", "for", "is"})


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(fold(text)) if t not in STOPWORDS]


class SearchIndex:
    def __init__(self) -> None:
        # workspace_id -> token -> document_id -> term frequency
        self._postings: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
        self._where: dict[str, str] = {}  # document_id -> workspace_id

    def index_document(self, workspace_id: str, document_id: str, title: str, content: str) -> None:
        self.remove_document(document_id)
        postings = self._postings[workspace_id]
        for token in tokenize(title):
            postings[token][document_id] += 3  # titles weigh more
        for token in tokenize(content):
            postings[token][document_id] += 1
        self._where[document_id] = workspace_id

    def remove_document(self, document_id: str) -> None:
        workspace_id = self._where.pop(document_id, None)
        if workspace_id is None:
            return
        postings = self._postings[workspace_id]
        for token in list(postings):
            postings[token].pop(document_id, None)
            if not postings[token]:
                del postings[token]

    def search(self, workspace_id: str, query: str, limit: int = 20) -> list[str]:
        tokens = tokenize(query)
        if not tokens:
            return []
        postings = self._postings.get(workspace_id, {})
        scores: Counter[str] = Counter()
        for i, token in enumerate(tokens):
            matches = postings.get(token, Counter())
            if i == 0:
                candidates = set(matches)
            else:
                candidates &= set(matches)
            for doc_id, tf in matches.items():
                scores[doc_id] += tf
        ranked = sorted(candidates, key=lambda d: (-scores[d], d))
        return ranked[:limit]

    def indexed(self, workspace_id: str) -> set[str]:
        return {d for d, ws in self._where.items() if ws == workspace_id}
