"""Evaluation of queries against a store.

A query is evaluated at an instant ``end_ms``. A selector with a range (``cpu[5m]``) or a call
covers the window ``[end_ms - range, end_ms)``; a bare selector without a range returns the last
point of each series inside the lookback window ``[end_ms - lookback, end_ms)``. Series with no
point in the window are left out of the result. All times are milliseconds.

:meth:`QueryEngine.run_many` evaluates several queries at the same instant, as the alert evaluator
and ``metricsd query`` do; a window of a series that several of them select is read from the store
only once.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple, Union

from ..errors import QueryError
from ..model import Point, SeriesKey, format_key
from ..store import SeriesStore
from . import functions
from .parser import Call, Expr, Selector, parse_query

DEFAULT_LOOKBACK_MS = 5 * 60 * 1000
DEFAULT_RANGE_MS = 5 * 60 * 1000


@dataclass(frozen=True)
class QueryResult:
    key: SeriesKey
    value: float
    ts: int
    points: int

    def __str__(self) -> str:
        return f"{format_key(self.key)} {self.value:g}"


class QueryEngine:
    def __init__(
        self,
        store: SeriesStore,
        *,
        lookback_ms: int = DEFAULT_LOOKBACK_MS,
        default_range_ms: int = DEFAULT_RANGE_MS,
    ) -> None:
        self.store = store
        self.lookback_ms = lookback_ms
        self.default_range_ms = default_range_ms
        self._windows: Optional[Dict[Tuple[SeriesKey, int, int], List[Point]]] = None

    def run_many(self, queries: Sequence[Union[str, Expr]], end_ms: int) -> List[List[QueryResult]]:
        """Evaluate every query at ``end_ms``; one result list per query, in order."""
        self._windows = {}
        try:
            return [self.run(query, end_ms) for query in queries]
        finally:
            self._windows = None

    def run(self, query: Union[str, Expr], end_ms: int) -> List[QueryResult]:
        expr = parse_query(query) if isinstance(query, str) else query
        if isinstance(expr, Call):
            functions.check_call(expr.fn, expr.args)
            return self._call(expr, end_ms)
        if expr.range_ms is not None:
            raise QueryError("a range selector needs a function, e.g. avg(cpu[5m])")
        return self._instant(expr, end_ms)

    def _keys(self, selector: Selector) -> List[SeriesKey]:
        return self.store.keys(selector.name, selector.matchers)

    def _range(self, key: SeriesKey, start_ms: int, end_ms: int) -> List[Point]:
        if self._windows is None:
            return self.store.range(key, start_ms, end_ms)
        window = (key, start_ms, end_ms)
        if window not in self._windows:
            self._windows[window] = self.store.range(key, start_ms, end_ms)
        return self._windows[window]

    def _instant(self, selector: Selector, end_ms: int) -> List[QueryResult]:
        results = []
        for key in self._keys(selector):
            points = self._range(key, end_ms - self.lookback_ms, end_ms)
            if points:
                ts, value = points[-1]
                results.append(QueryResult(key, value, ts, len(points)))
        return results

    def _call(self, call: Call, end_ms: int) -> List[QueryResult]:
        window_ms = call.selector.range_ms if call.selector.range_ms is not None else self.default_range_ms
        start_ms = end_ms - window_ms
        results = []
        for key in self._keys(call.selector):
            points = self._range(key, start_ms, end_ms)
            if not points:
                continue
            last_ts = points[-1][0]
            count = len(points)
            value: Optional[float] = functions.apply(call.fn, points, call.args)
            if value is not None:
                results.append(QueryResult(key, value, last_ts, count))
        return results
