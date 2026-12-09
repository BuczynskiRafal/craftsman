"""Retry policies with exponential backoff.

A policy answers two questions after an attempt failed: may the job be tried again, and how long
to wait before the next attempt. Attempts are numbered from 1; ``delay_for(n)`` is the wait after
attempt ``n`` failed, so the first retry waits ``base_delay`` seconds, the second
``base_delay * factor`` and so on, capped at ``max_delay``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Mapping

from jobrunner.errors import JobDefinitionError


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 1
    base_delay: float = 1.0
    factor: float = 2.0
    max_delay: float = 60.0
    retry_on: tuple[type[BaseException], ...] = field(default=(Exception,))

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise JobDefinitionError("retry: attempts must be at least 1")
        if self.base_delay < 0 or self.max_delay < 0:
            raise JobDefinitionError("retry: delays cannot be negative")
        if self.factor < 1:
            raise JobDefinitionError("retry: factor must be at least 1")

    @property
    def retries(self) -> int:
        """How many times a job may be retried after its first attempt."""
        return self.max_attempts - 1

    def delay_for(self, attempt: int) -> float:
        """Seconds to wait after attempt number ``attempt`` (1-based) failed."""
        if attempt < 1:
            raise ValueError("attempts are numbered from 1")
        return min(self.base_delay * self.factor ** (attempt - 1), self.max_delay)

    def delays(self) -> Iterator[float]:
        """The waits between all attempts, in order (``retries`` values)."""
        for attempt in range(1, self.max_attempts):
            yield self.delay_for(attempt)

    def should_retry(self, attempt: int, error: BaseException) -> bool:
        """True when attempt ``attempt`` failed with ``error`` and another attempt is allowed."""
        return attempt < self.max_attempts and isinstance(error, self.retry_on)

    def total_delay(self) -> float:
        return sum(self.delays())

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempts": self.max_attempts,
            "delay": self.base_delay,
            "factor": self.factor,
            "max_delay": self.max_delay,
        }


NO_RETRY = RetryPolicy()


def policy_from_dict(data: Mapping[str, Any] | None, default: RetryPolicy = NO_RETRY) -> RetryPolicy:
    """A policy from the ``retry`` object of a jobfile; missing keys come from ``default``."""
    if data is None:
        return default
    if not isinstance(data, Mapping):
        raise JobDefinitionError("retry must be an object")
    unknown = set(data) - {"attempts", "delay", "factor", "max_delay"}
    if unknown:
        raise JobDefinitionError("retry: unknown keys " + ", ".join(sorted(unknown)))
    try:
        return RetryPolicy(
            max_attempts=int(data.get("attempts", default.max_attempts)),
            base_delay=float(data.get("delay", default.base_delay)),
            factor=float(data.get("factor", default.factor)),
            max_delay=float(data.get("max_delay", default.max_delay)),
        )
    except (TypeError, ValueError) as exc:
        raise JobDefinitionError(f"retry: {exc}") from None
