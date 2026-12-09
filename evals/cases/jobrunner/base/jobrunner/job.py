"""Job definitions.

A :class:`Job` is immutable: a name, the callable that does the work, the names of the jobs it
depends on, and its settings. The callable receives a :class:`jobrunner.context.JobContext` and
its return value becomes the job's output, which dependent jobs can read through the context.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping

from jobrunner.errors import JobDefinitionError
from jobrunner.retry import NO_RETRY, RetryPolicy

NAME_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")

JobFunc = Callable[[Any], Any]


def validate_name(name: str) -> str:
    """``name`` if it is a valid job name (lower case, digits, ``_ . -``, at most 64 chars)."""
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise JobDefinitionError(f"invalid job name {name!r}")
    return name


@dataclass(frozen=True)
class Job:
    name: str
    func: JobFunc
    deps: tuple[str, ...] = ()
    retry: RetryPolicy = NO_RETRY
    timeout: float | None = None
    tags: frozenset[str] = frozenset()
    priority: int = 0
    params: Mapping[str, Any] = field(default_factory=dict)
    description: str = ""

    def __post_init__(self) -> None:
        validate_name(self.name)
        if not callable(self.func):
            raise JobDefinitionError(f"job {self.name}: func is not callable")
        deps = tuple(self.deps)
        for dep in deps:
            validate_name(dep)
        if self.name in deps:
            raise JobDefinitionError(f"job {self.name} depends on itself")
        if len(set(deps)) != len(deps):
            raise JobDefinitionError(f"job {self.name}: duplicate dependency")
        if self.timeout is not None and self.timeout <= 0:
            raise JobDefinitionError(f"job {self.name}: timeout must be positive")
        object.__setattr__(self, "deps", deps)
        object.__setattr__(self, "tags", frozenset(self.tags))
        # Params are shared by every attempt and every reader: freeze a copy.
        object.__setattr__(self, "params", MappingProxyType(dict(self.params)))

    def has_tag(self, tag: str) -> bool:
        return tag in self.tags

    def describe(self) -> str:
        parts = [self.name]
        if self.deps:
            parts.append("<- " + ", ".join(self.deps))
        if self.tags:
            parts.append("[" + ", ".join(sorted(self.tags)) + "]")
        return " ".join(parts)


def make_job(name: str, func: JobFunc, deps: Iterable[str] = (), **settings: Any) -> Job:
    """Shorthand used by the registry and the tests."""
    return Job(name=name, func=func, deps=tuple(deps), **settings)
