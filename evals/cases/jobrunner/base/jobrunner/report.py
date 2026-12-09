"""Text reports for the CLI: a finished run, and the state of every job."""

from __future__ import annotations

from typing import Iterable, Sequence

from jobrunner.graph import Graph
from jobrunner.result import JobResult
from jobrunner.state import StateFile
from jobrunner.status import Status
from jobrunner.summary import RunSummary
from jobrunner.timeutil import format_duration, format_ts

MARKS = {
    Status.PENDING: " ",
    Status.SUCCEEDED: "+",
    Status.FAILED: "!",
    Status.SKIPPED: "-",
    Status.CANCELLED: "x",
}


def _table(rows: Sequence[Sequence[str]]) -> list[str]:
    if not rows:
        return []
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return ["  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows]


def render_run(summary: RunSummary, results: Iterable[JobResult]) -> str:
    rows = [("", "job", "status", "tries", "time", "error")]
    for result in results:
        rows.append(
            (
                MARKS[result.status],
                result.name,
                result.status.value,
                str(result.attempts),
                format_duration(result.duration),
                result.error or "",
            )
        )
    lines = [f"run {summary.run_id}"]
    lines += _table(rows)
    verdict = "ok" if summary.ok else "FAILED"
    lines.append(
        f"{verdict}: {summary.succeeded} succeeded, {summary.failed} failed, {summary.skipped} skipped, "
        f"{summary.cancelled} cancelled, {summary.retries} retries in {format_duration(summary.duration)}"
    )
    return "\n".join(lines)


def render_status(graph: Graph, state: StateFile) -> str:
    """One line per job of the graph, with its last status, attempts and time."""
    rows = [("", "job", "status", "tries", "finished", "run")]
    for name in graph.names():
        status = state.status(name)
        entry = state.entry(name)
        rows.append(
            (
                MARKS[status],
                name,
                status.value,
                str(entry.get("attempts", "")),
                format_ts(entry.get("finished_at")),
                entry.get("run_id") or "",
            )
        )
    lines = _table(rows)
    orphans = [name for name in state.names() if name not in graph]
    if orphans:
        lines.append("not in the jobfile any more: " + ", ".join(orphans))
    return "\n".join(lines)


def render_summary_line(summary: RunSummary) -> str:
    verdict = "ok" if summary.ok else "FAILED"
    return f"{summary.run_id} {verdict} {summary.succeeded}/{summary.total} last={summary.last_job or '-'}"
