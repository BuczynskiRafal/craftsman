"""The dependency graph of a set of jobs.

Order is deterministic everywhere: among jobs that could go next, the one with the highest
``priority`` comes first, and on equal priority the one declared first. The CLI, the plan and the
executor all rely on this so that two runs of the same jobfile behave the same. With more than
one worker, jobs that are ready together start in that order; they may finish in any order.
"""

from __future__ import annotations

import heapq
from typing import Collection, Iterable, Iterator

from jobrunner.errors import CycleError, JobDefinitionError
from jobrunner.job import Job


class Graph:
    def __init__(self, jobs: Iterable[Job] = ()) -> None:
        self._jobs: dict[str, Job] = {}
        self._index: dict[str, int] = {}
        self._dependents: dict[str, list[str]] = {}
        for job in jobs:
            self.add(job)

    # --- building ---------------------------------------------------------------------------

    def add(self, job: Job) -> None:
        if job.name in self._jobs:
            raise JobDefinitionError(f"duplicate job {job.name}")
        self._index[job.name] = len(self._jobs)
        self._jobs[job.name] = job
        for dep in job.deps:
            self._dependents.setdefault(dep, []).append(job.name)

    def validate(self, allow_external: bool = False) -> None:
        """Check that every dependency exists and that there is no cycle.

        With ``allow_external`` a dependency may name a job outside this graph (a subgraph of a
        bigger one); it is then treated as a precondition and not checked.
        """
        if not allow_external:
            for job in self._jobs.values():
                for dep in job.deps:
                    if dep not in self._jobs:
                        raise JobDefinitionError(f"job {job.name} depends on unknown job {dep}")
        order = self._kahn()
        if len(order) != len(self._jobs):
            stuck = sorted(set(self._jobs) - {job.name for job in order})
            raise CycleError(stuck)

    # --- queries ----------------------------------------------------------------------------

    def __contains__(self, name: object) -> bool:
        return name in self._jobs

    def __len__(self) -> int:
        return len(self._jobs)

    def __iter__(self) -> Iterator[Job]:
        return iter(self._jobs.values())

    def get(self, name: str) -> Job:
        try:
            return self._jobs[name]
        except KeyError:
            raise KeyError(f"unknown job {name}") from None

    def names(self) -> list[str]:
        """Job names in declaration order."""
        return list(self._jobs)

    def jobs(self) -> list[Job]:
        return list(self._jobs.values())

    def dependents(self, name: str) -> list[str]:
        """Jobs that depend directly on ``name`` (only jobs of this graph), in declaration order."""
        return [n for n in self._dependents.get(name, []) if n in self._jobs]

    def descendants(self, name: str) -> set[str]:
        """Every job that depends on ``name``, directly or not."""
        seen: set[str] = set()
        stack = list(self.dependents(name))
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.add(current)
                stack.extend(self.dependents(current))
        return seen

    def ancestors(self, name: str) -> set[str]:
        """Every job of this graph that ``name`` depends on, directly or not."""
        seen: set[str] = set()
        stack = [d for d in self.get(name).deps if d in self._jobs]
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.add(current)
                stack.extend(d for d in self._jobs[current].deps if d in self._jobs)
        return seen

    def external_deps(self) -> set[str]:
        """Dependencies that name jobs outside this graph."""
        return {dep for job in self._jobs.values() for dep in job.deps if dep not in self._jobs}

    def _key(self, name: str) -> tuple[int, int]:
        return (-self._jobs[name].priority, self._index[name])

    def ready(self, done: Collection[str], running: Collection[str] = ()) -> Iterator[Job]:
        """Jobs not in ``done`` or ``running`` whose dependencies are all in ``done``.

        Yields them in scheduling order. The scheduler asks again every time a job finishes, so
        the candidates are computed lazily and the order key once per call.
        """
        keys = sorted(
            (self._key(name), name)
            for name, job in self._jobs.items()
            if name not in done and name not in running
        )
        for _, name in keys:
            job = self._jobs[name]
            if all(dep in done for dep in job.deps):
                yield job

    def remaining(self, done: Collection[str]) -> list[str]:
        """Names of the jobs not in ``done``, in declaration order."""
        return [name for name in self._jobs if name not in done]

    def topological_order(self) -> list[Job]:
        """Every job, dependencies first, in scheduling order. Raises CycleError on a cycle.

        Dependencies outside the graph are ignored here.
        """
        order = self._kahn()
        if len(order) != len(self._jobs):
            raise CycleError(sorted(set(self._jobs) - {job.name for job in order}))
        return order

    def _kahn(self) -> list[Job]:
        indegree = {
            name: sum(1 for dep in job.deps if dep in self._jobs) for name, job in self._jobs.items()
        }
        heap = [(self._key(name), name) for name, count in indegree.items() if count == 0]
        heapq.heapify(heap)
        order: list[Job] = []
        while heap:
            _, name = heapq.heappop(heap)
            order.append(self._jobs[name])
            for child in self.dependents(name):
                indegree[child] -= 1
                if indegree[child] == 0:
                    heapq.heappush(heap, (self._key(child), child))
        return order

    def subgraph(self, names: Iterable[str]) -> "Graph":
        """A graph with only ``names`` (in this graph's declaration order).

        Dependencies on jobs that are left out stay on the jobs; see ``validate(allow_external)``.
        """
        wanted = set(names)
        unknown = wanted - set(self._jobs)
        if unknown:
            raise KeyError("unknown jobs: " + ", ".join(sorted(unknown)))
        return Graph(job for name, job in self._jobs.items() if name in wanted)
