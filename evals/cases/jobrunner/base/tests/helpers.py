"""Shared test helpers: job functions with controllable behaviour and a temp directory case."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable

from jobrunner.graph import Graph
from jobrunner.job import Job
from jobrunner.retry import RetryPolicy


class Calls:
    """Records the job names (and attempts) of every call of the functions it makes."""

    def __init__(self) -> None:
        self.log: list[tuple[str, int]] = []

    def names(self) -> list[str]:
        return [name for name, _ in self.log]

    def ok(self, value: Any = None) -> Callable[[Any], Any]:
        def func(ctx: Any) -> Any:
            self.log.append((ctx.name, ctx.attempt))
            return value if value is not None else f"{ctx.name}-out"

        return func

    def fail(self, message: str = "boom", exc: type[Exception] = RuntimeError) -> Callable[[Any], Any]:
        def func(ctx: Any) -> Any:
            self.log.append((ctx.name, ctx.attempt))
            raise exc(message)

        return func

    def flaky(self, failures: int, value: Any = "done") -> Callable[[Any], Any]:
        """Fails the first ``failures`` attempts, then returns ``value``."""

        def func(ctx: Any) -> Any:
            self.log.append((ctx.name, ctx.attempt))
            if ctx.attempt <= failures:
                raise TimeoutError(f"attempt {ctx.attempt}")
            return value

        return func

    def slow(self, seconds: float, value: Any = None) -> Callable[[Any], Any]:
        """Advances the (fake) clock of the context by ``seconds``."""

        def func(ctx: Any) -> Any:
            self.log.append((ctx.name, ctx.attempt))
            ctx.clock.advance(seconds)
            return value if value is not None else f"{ctx.name}-out"

        return func


def job(name: str, func: Callable[[Any], Any], deps: tuple[str, ...] | list[str] = (), **settings: Any) -> Job:
    return Job(name, func, tuple(deps), **settings)


def retrying(attempts: int, delay: float = 1.0, factor: float = 2.0) -> RetryPolicy:
    return RetryPolicy(max_attempts=attempts, base_delay=delay, factor=factor)


def chain(calls: Calls, *names: str) -> Graph:
    """a -> b -> c ...: every job depends on the previous one."""
    jobs = []
    previous: tuple[str, ...] = ()
    for name in names:
        jobs.append(job(name, calls.ok(), previous))
        previous = (name,)
    return Graph(jobs)


def diamond(calls: Calls) -> Graph:
    """fetch -> (left, right) -> merge."""
    return Graph(
        [
            job("fetch", calls.ok()),
            job("left", calls.ok(), ["fetch"]),
            job("right", calls.ok(), ["fetch"]),
            job("merge", calls.ok(), ["left", "right"]),
        ]
    )


class TempDirCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write_json(self, name: str, data: Any) -> Path:
        path = self.tmp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path


# Job functions referenced by "call" entries in test jobfiles.

def fn_ok(ctx: Any) -> str:
    return f"{ctx.name}:{ctx.param('value', 'ok')}"


def fn_fail(ctx: Any) -> None:
    raise RuntimeError(f"{ctx.name} failed")


def fn_sum_upstream(ctx: Any) -> int:
    return sum(int(v) for v in ctx.upstream.values() if isinstance(v, int)) + int(ctx.param("add", 0))


def fn_number(ctx: Any) -> int:
    return int(ctx.param("n", 1))
