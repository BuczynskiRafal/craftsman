"""Shared test helpers."""

from __future__ import annotations

import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path


class TempDirTestCase(unittest.TestCase):
    """A TestCase with a fresh temporary directory in ``self.tmp``."""

    def setUp(self) -> None:
        super().setUp()
        self.tmp = Path(tempfile.mkdtemp(prefix="ingestor-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write_text(self, name: str, text: str) -> Path:
        path = self.tmp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_csv(self, name: str, header: list, rows: list) -> Path:
        path = self.tmp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def write_jsonl(self, name: str, records: list) -> Path:
        return self.write_text(name, "".join(json.dumps(r) + "\n" for r in records))

    def write_json(self, name: str, data) -> Path:
        return self.write_text(name, json.dumps(data, indent=2))

    def read_csv(self, path) -> list[dict]:
        with open(path, encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    def read_jsonl(self, path) -> list[dict]:
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]


class FakeClock:
    """A monotonic clock that advances by ``step`` seconds on every call."""

    def __init__(self, start: float = 100.0, step: float = 0.0) -> None:
        self.now = start
        self.step = step

    def __call__(self) -> float:
        value = self.now
        self.now += self.step
        return value

    def advance(self, seconds: float) -> None:
        self.now += seconds
