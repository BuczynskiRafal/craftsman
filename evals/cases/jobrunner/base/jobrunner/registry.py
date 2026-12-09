"""A registry of jobs declared in Python code with the ``@job`` decorator.

    registry = Registry()

    @registry.job(deps=["fetch"], retry=RetryPolicy(max_attempts=3))
    def transform(ctx):
        return clean(ctx.output_of("fetch"))
"""

from __future__ import annotations

from typing import Any, Callable, Iterable

from jobrunner.errors import JobDefinitionError
from jobrunner.graph import Graph
from jobrunner.job import Job, JobFunc


class Registry:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def add(self, job: Job) -> Job:
        if job.name in self._jobs:
            raise JobDefinitionError(f"job {job.name} is already registered")
        self._jobs[job.name] = job
        return job

    def job(
        self, name: str | None = None, deps: Iterable[str] = (), **settings: Any
    ) -> Callable[[JobFunc], JobFunc]:
        """Decorator: register the function as a job. The name defaults to the function name
        with underscores turned into dashes."""

        def decorate(func: JobFunc) -> JobFunc:
            job_name = name or func.__name__.replace("_", "-")
            description = settings.pop("description", None) or (func.__doc__ or "").strip()
            self.add(Job(job_name, func, tuple(deps), description=description, **settings))
            return func

        return decorate

    def names(self) -> list[str]:
        return list(self._jobs)

    def __contains__(self, name: object) -> bool:
        return name in self._jobs

    def __len__(self) -> int:
        return len(self._jobs)

    def graph(self) -> Graph:
        """A validated graph of every registered job."""
        graph = Graph(self._jobs.values())
        graph.validate()
        return graph
