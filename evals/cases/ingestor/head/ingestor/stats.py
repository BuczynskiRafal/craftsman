"""Per-stage statistics of a pipeline run.

Every stage of a streaming pipeline is wrapped with :meth:`PipelineStats.track`, which counts the
records the stage produces and the time spent producing them. Because stages pull records from
the stage before them, the time of a stage includes the time of every stage upstream of it; the
difference between two neighbouring stages is the cost of the later one.

An :class:`~ingestor.errors.IngestError` passes through every stage downstream of the one that
raised it; it is counted only in that stage, whose name is stored in the error's ``stage``.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Callable, Iterable, Iterator

from .errors import IngestError


@dataclass
class StageStats:
    """Counters of one stage. ``elapsed_ms`` is cumulative (see the module docstring)."""

    name: str
    records_out: int = 0
    errors: int = 0
    last_error: str = ""
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


class PipelineStats:
    """The statistics of all stages, in pipeline order."""

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._stages: dict[str, StageStats] = {}

    def stage(self, name: str) -> StageStats:
        """Return the counters of ``name``, creating them on first use."""
        if name not in self._stages:
            self._stages[name] = StageStats(name)
        return self._stages[name]

    def track(self, name: str, records: Iterable[dict]) -> Iterator[dict]:
        """Return a stream of the records of ``records`` that counts them under stage ``name``.

        The stage is registered right away, so stages are listed in the order they were chained.
        """
        return self._counted(self.stage(name), iter(records))

    def _counted(self, stage: StageStats, iterator: Iterator[dict]) -> Iterator[dict]:
        while True:
            started = self._clock()
            try:
                record = next(iterator)
            except StopIteration:
                break
            except IngestError as exc:
                if not getattr(exc, "stage", None):
                    exc.stage = stage.name
                    stage.errors += 1
                    stage.last_error = str(exc)
                raise
            finally:
                stage.elapsed_ms += (self._clock() - started) * 1000.0
            stage.records_out += 1
            yield record

    def names(self) -> list[str]:
        return list(self._stages)

    def to_list(self) -> list[dict]:
        return [s.to_dict() for s in self._stages.values()]

    def total_errors(self) -> int:
        return sum(s.errors for s in self._stages.values())

    def format_text(self) -> str:
        if not self._stages:
            return ""
        width = max(len(n) for n in self._stages)
        lines = []
        for stage in self._stages.values():
            line = f"  {stage.name:<{width}}  {stage.records_out:>8} out  {stage.elapsed_ms:>9.1f} ms"
            if stage.errors:
                line += f"  {stage.errors} error(s): {stage.last_error}"
            lines.append(line)
        return "\n".join(lines)
