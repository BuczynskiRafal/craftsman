"""Small helpers for working with record streams.

Since 1.5 every stage takes and returns an iterator of records, so a pipeline holds only a few
records in memory at a time. A stream can be consumed only once; these helpers make the common
"look at the beginning, then process everything" patterns explicit.
"""

from __future__ import annotations

import itertools
from typing import Iterable, Iterator, TypeVar

T = TypeVar("T")


def take(iterable: Iterable[T], n: int) -> list[T]:
    """Return the first ``n`` items of ``iterable`` as a list."""
    return list(itertools.islice(iterable, n))


def peek(iterable: Iterable[T], n: int = 1) -> tuple[list[T], Iterator[T]]:
    """Return ``(head, stream)``: the first ``n`` items and an iterator over *all* items.

    ``stream`` starts with the items of ``head`` again, so nothing is lost.
    """
    iterator = iter(iterable)
    head = list(itertools.islice(iterator, n))
    return head, itertools.chain(head, iterator)


def chunked(iterable: Iterable[T], size: int) -> Iterator[list[T]]:
    """Yield lists of up to ``size`` consecutive items."""
    if size < 1:
        raise ValueError("size must be at least 1")
    iterator = iter(iterable)
    while True:
        chunk = list(itertools.islice(iterator, size))
        if not chunk:
            return
        yield chunk


def drain(iterable: Iterable[object]) -> int:
    """Consume ``iterable`` completely and return the number of items."""
    count = 0
    for _ in iterable:
        count += 1
    return count
