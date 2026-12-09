"""What a job function receives."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Mapping

from jobrunner.clock import Clock, SystemClock


@dataclass
class JobContext:
    """Information about the current attempt of a job.

    ``upstream`` maps the name of every dependency to its output. ``attempt`` starts at 1.
    """

    name: str
    run_id: str
    attempt: int = 1
    params: Mapping[str, Any] = field(default_factory=dict)
    upstream: Mapping[str, Any] = field(default_factory=dict)
    timeout: float | None = None
    clock: Clock = field(default_factory=SystemClock)
    log: logging.Logger = field(default_factory=lambda: logging.getLogger("jobrunner.job"))

    def output_of(self, dep: str) -> Any:
        """The output of dependency ``dep``; KeyError if ``dep`` is not a dependency of this job."""
        try:
            return self.upstream[dep]
        except KeyError:
            raise KeyError(f"{dep} is not a dependency of {self.name}") from None

    def param(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)

    @property
    def is_retry(self) -> bool:
        return self.attempt > 1
