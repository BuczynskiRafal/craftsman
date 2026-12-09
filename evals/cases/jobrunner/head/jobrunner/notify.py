"""Built-in hooks: a progress printer and a JSON-lines event log."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, TextIO

from jobrunner.timeutil import format_duration, format_ts

SYMBOLS = {"job_success": "ok", "job_failure": "FAIL", "job_skip": "skip", "job_retry": "retry"}


class ProgressPrinter:
    """Prints one line per finished job, retry and skip to ``stream``.

        [ok]    build (1.2s)
        [retry] upload attempt 1 failed, next in 2.0s: TimeoutError
    """

    def __init__(self, stream: TextIO) -> None:
        self.stream = stream
        self._lock = threading.Lock()

    def install(self, hooks: Any) -> None:
        for event in SYMBOLS:
            hooks.register(event, self)

    def __call__(self, event: str, **payload: Any) -> None:
        line = self.format(event, payload)
        if line:
            with self._lock:
                self.stream.write(line + "\n")
                self.stream.flush()

    @staticmethod
    def format(event: str, payload: dict[str, Any]) -> str:
        symbol = SYMBOLS.get(event)
        if symbol is None:
            return ""
        job = payload["job"]
        head = f"[{symbol}]".ljust(8) + job.name
        if event == "job_retry":
            return f"{head} attempt {payload['attempt']} failed, next in {payload['delay']:.1f}s: {payload['error']}"
        result = payload["result"]
        if event == "job_success":
            return f"{head} ({format_duration(result.duration)})"
        return f"{head}: {result.error}" if result.error else head


class EventLog:
    """Appends one JSON object per event to a file (JSON lines), for dashboards to tail.

    Each event is written with a single ``write`` of a complete line and the file is opened per
    event, so a reader never sees a partial line from an earlier event and log rotation works.
    Worker threads report job events concurrently; a lock keeps their lines apart.
    """

    def __init__(self, path: Path, clock: Any) -> None:
        self.path = Path(path)
        self.clock = clock
        self._lock = threading.Lock()

    def install(self, hooks: Any) -> None:
        hooks.register_all(self)

    def __call__(self, event: str, **payload: Any) -> None:
        record: dict[str, Any] = {"event": event, "at": format_ts(self.clock.now()), "run_id": payload.get("run_id")}
        if "job" in payload:
            record["job"] = payload["job"].name
        if "result" in payload:
            record["status"] = payload["result"].status.value
            record["duration"] = round(payload["result"].duration, 3)
        if "attempt" in payload:
            record["attempt"] = payload["attempt"]
        if "result" in payload and payload["result"].worker:
            record["worker"] = payload["result"].worker
        if event == "run_end":
            record["jobs"] = len(payload.get("results", []))
        line = json.dumps(record, sort_keys=True) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(line)
