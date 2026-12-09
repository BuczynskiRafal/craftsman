"""Evaluation of queries against a store.

A query is evaluated at an instant ``end``. A selector with a range (``cpu[5m]``) or a call covers
the window ``[end - range, end)``; a bare selector without a range returns the last point of each
series inside the lookback window ``[end - lookback, end)``. Series with no point in the window are
left out of the result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Union

from ..errors import QueryError
from ..model import SeriesKey, format_key
from ..store import SeriesStore
from . import functions
from .parser import Call, Expr, Selector, parse_query

DEFAULT_LOOKBACK = 300.0
DEFAULT_RANGE = 300.0


@dataclass(frozen=True)
class QueryResult:
    key: SeriesKey
    value: float
    ts: float
    points: int

    def __str__(self) -> str:
        return f"{format_key(self.key)} {self.value:g}"


class QueryEngine:
    def __init__(
        self, store: SeriesStore, *, lookback: float = DEFAULT_LOOKBACK, default_range: float = DEFAULT_RANGE
    ) -> None:
        self.store = store
        self.lookback = lookback
        self.default_range = default_range

    def run(self, query: Union[str, Expr], end: float) -> List[QueryResult]:
        expr = parse_query(query) if isinstance(query, str) else query
        if isinstance(expr, Call):
            functions.check_call(expr.fn, expr.args)
            return self._call(expr, end)
        if expr.range is not None:
            raise QueryError("a range selector needs a function, e.g. avg(cpu[5m])")
        return self._instant(expr, end)

    def _keys(self, selector: Selector) -> List[SeriesKey]:
        return self.store.keys(selector.name, selector.matchers)

    def _instant(self, selector: Selector, end: float) -> List[QueryResult]:
        results = []
        for key in self._keys(selector):
            points = self.store.range(key, end - self.lookback, end)
            if points:
                ts, value = points[-1]
                results.append(QueryResult(key, value, ts, len(points)))
        return results

    def _call(self, call: Call, end: float) -> List[QueryResult]:
        window = call.selector.range if call.selector.range is not None else self.default_range
        start = end - window
        results = []
        for key in self._keys(call.selector):
            points = self.store.range(key, start, end)
            if not points:
                continue
            last_ts = points[-1][0]
            count = len(points)
            value: Optional[float] = functions.apply(call.fn, points, call.args)
            if value is not None:
                results.append(QueryResult(key, value, last_ts, count))
        return results
