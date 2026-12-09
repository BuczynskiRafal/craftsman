"""Shared test fixtures."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from typing import Dict, Iterable, Optional, Tuple

from metricsd.model import SeriesKey, series_key
from metricsd.store import SeriesStore

# 2023-11-14 22:00:00 UTC: a whole hour, so 5m and 1h buckets start here.
T0 = 1_699_999_200.0


def key(name: str, **labels: str) -> SeriesKey:
    return series_key(name, labels)


def make_store(series: Dict[SeriesKey, Iterable[Tuple[float, float]]]) -> SeriesStore:
    store = SeriesStore()
    for k, points in series.items():
        store.extend(k, points)
    return store


class TempDirTestCase(unittest.TestCase):
    """A test case with a fresh temporary directory in ``self.dir``."""

    def setUp(self) -> None:
        super().setUp()
        self.dir = tempfile.mkdtemp(prefix="metricsd-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def path(self, name: str) -> str:
        return os.path.join(self.dir, name)

    def write(self, name: str, text: str) -> str:
        path = self.path(name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def read(self, name: str) -> str:
        with open(self.path(name), encoding="utf-8") as handle:
            return handle.read()


def series_points(store: SeriesStore, k: SeriesKey, start: Optional[float] = None) -> list:
    return store.range(k, start)
