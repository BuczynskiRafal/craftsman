"""Dry run: which jobs would run, grouped in waves.

Wave 1 holds the jobs that can start at once, wave 2 the jobs that only wait for wave 1, and so
on. ``jobrunner plan`` prints it; nothing is executed and the state is not touched.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from jobrunner.errors import BlockedError
from jobrunner.graph import Graph


@dataclass(frozen=True)
class Wave:
    index: int
    jobs: tuple[str, ...]


def build_plan(graph: Graph, done: Iterable[str] = ()) -> list[Wave]:
    """The waves of ``graph`` when the jobs in ``done`` already succeeded.

    Raises BlockedError when some jobs can never start (a dependency outside the graph that is
    not in ``done``).
    """
    done = set(done)
    pending = [name for name in graph.names() if name not in done]
    waves: list[Wave] = []
    while pending:
        ready = graph.ready(done)
        if not ready:
            raise BlockedError(pending)
        names = tuple(job.name for job in ready)
        waves.append(Wave(len(waves) + 1, names))
        done.update(names)
        pending = [name for name in pending if name not in done]
    return waves


def render_plan(waves: list[Wave]) -> str:
    if not waves:
        return "nothing to run"
    lines = []
    for wave in waves:
        lines.append(f"wave {wave.index}: " + ", ".join(wave.jobs))
    total = sum(len(wave.jobs) for wave in waves)
    lines.append(f"{total} job(s) in {len(waves)} wave(s)")
    return "\n".join(lines)
