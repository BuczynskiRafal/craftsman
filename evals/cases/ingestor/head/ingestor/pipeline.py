"""The configured pipeline: read, validate, transform, deduplicate, enrich, write.

Stages run in that fixed order. Each stage is a generator that pulls records from the stage
before it, so a run holds only a few records in memory at a time, whatever the size of the input
(``dedup keep=last``, unique schema fields and ``output.columns=union`` are the exceptions: they
need the whole input before they can produce anything). Every stage keeps the order of its input.

With a ``checkpoint`` section the run saves its position every ``checkpoint.every`` written
records, and a run started with ``resume=True`` continues from the last checkpoint.

A run that fails with an :class:`~ingestor.errors.IngestError` still returns its report, with the
error in ``report.error`` and the failing stage in the stage statistics, so that the report file
shows how far the run got. Without a checkpoint nothing is written; with one, the output up to the
last checkpoint and the checkpoint itself are kept for ``resume=True``.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable, Iterator

from .checkpoint import (
    Checkpoint,
    check_matches,
    clear_checkpoint,
    load_checkpoint,
    restore_size,
    save_checkpoint,
)
from .config import PipelineConfig
from .dedup import Deduplicator
from .enrich import Enricher
from .errors import ConfigError, IngestError
from .lookup import LookupTable
from .readers import ReaderOptions, RecordSource
from .report import RunReport
from .stats import PipelineStats
from .transforms import build_transforms
from .validate import Reject, validate_stream
from .writers import dumps, output_handle, write_records


def reader_options(config: PipelineConfig) -> ReaderOptions:
    return ReaderOptions(
        encoding=config.input.encoding,
        delimiter=config.input.delimiter,
        on_error=config.input.on_error,
    )


def build_enricher(config: PipelineConfig, clock: Callable[[], float] = time.monotonic) -> Enricher | None:
    if config.enrich is None:
        return None
    settings = config.enrich
    table = LookupTable(settings.table, settings.table_key, refresh_seconds=settings.refresh_seconds, clock=clock)
    return Enricher(
        table,
        settings.key,
        fields=settings.fields,
        prefix=settings.prefix,
        on_missing=settings.on_missing,
        cache_size=settings.cache_size,
    )


def build_deduplicator(config: PipelineConfig) -> Deduplicator | None:
    if config.dedup is None:
        return None
    return Deduplicator(config.dedup.keys or None, config.dedup.keep)


class RejectSink:
    """Collects rejects and writes them to the rejects file in batches.

    The first :meth:`flush` opens the file with ``mode`` (see :mod:`ingestor.writers.base`); later
    flushes append. ``count`` is the number of rejects received so far.
    """

    def __init__(self, path: Path | None, mode: str = "atomic") -> None:
        self.path = path
        self.mode = mode
        self.count = 0
        self._pending: list[Reject] = []

    def add(self, reject: Reject) -> None:
        self.count += 1
        self._pending.append(reject)

    def flush(self) -> None:
        if self.path is None:
            self._pending.clear()
            return
        with output_handle(self.path, self.mode) as handle:
            for reject in self._pending:
                handle.write(dumps(reject.to_dict()))
                handle.write("\n")
        self._pending.clear()
        self.mode = "append"


def write_rejects(path, rejects: list[Reject]) -> None:
    sink = RejectSink(path)
    for reject in rejects:
        sink.add(reject)
    sink.flush()


class Pipeline:
    def __init__(
        self,
        config: PipelineConfig,
        clock: Callable[[], float] = time.perf_counter,
        resume: bool = False,
    ) -> None:
        self.config = config
        self.clock = clock
        self.resume = resume
        self.transforms = build_transforms(config.transforms)
        self.enricher = build_enricher(config)
        self.deduplicator = build_deduplicator(config)
        self.stats = PipelineStats(clock)

    def _load_checkpoint(self) -> Checkpoint | None:
        settings = self.config.checkpoint
        if settings is None:
            if self.resume:
                raise ConfigError("resuming needs a 'checkpoint' section in the configuration")
            return None
        if not self.resume:
            clear_checkpoint(settings.path)
            return None
        checkpoint = load_checkpoint(settings.path)
        if checkpoint is not None:
            check_matches(checkpoint, self.config.input.path)
        return checkpoint

    def stages(self, source: RecordSource, rejects: RejectSink, start_index: int = 0) -> Iterator[dict]:
        """Chain the configured stages over ``source``; return the stream to be written."""
        config = self.config
        records = self.stats.track("read", source)
        if config.schema is not None:
            records = self.stats.track(
                "validate",
                validate_stream(records, config.schema, config.on_invalid, rejects.add, start_index),
            )
        for position, transform in enumerate(self.transforms, 1):
            records = self.stats.track(f"{position}:{transform.op}", transform.stream(records))
        if self.deduplicator is not None:
            records = self.stats.track("dedup", self.deduplicator.stream(records))
        if self.enricher is not None:
            records = self.stats.track("enrich", self.enricher.stream(records))
        return records

    def run(self) -> RunReport:
        config = self.config
        started = self.clock()
        report = RunReport(input_path=str(config.input.path), output_path=str(config.output.path))
        checkpoint = self._load_checkpoint()

        mode = "atomic"
        if config.checkpoint is not None:
            mode = "append" if checkpoint is not None else "write"
        rejects = RejectSink(config.rejects, mode)
        written_before = checkpoint.written if checkpoint is not None else 0
        rejected_before = checkpoint.rejected if checkpoint is not None else 0

        with RecordSource(config.input.path, config.input.format, reader_options(config)) as source:
            if checkpoint is not None:
                restore_size(config.output.path, checkpoint.output_bytes)
                if config.rejects is not None:
                    restore_size(config.rejects, checkpoint.rejects_bytes)
                source.skip(checkpoint.offset)
                report.resumed_from = checkpoint.offset
            records = self.stages(source, rejects, report.resumed_from)
            if config.report.sample:
                report.capture_sample(records, config.report.sample)

            def on_flush(written: int) -> None:
                rejects.flush()
                save_checkpoint(
                    config.checkpoint.path,
                    Checkpoint(
                        input_path=str(config.input.path),
                        offset=source.position,
                        written=written_before + written,
                        rejected=rejected_before + rejects.count,
                        output_bytes=os.path.getsize(config.output.path),
                        rejects_bytes=os.path.getsize(config.rejects) if config.rejects is not None else 0,
                    ),
                )
                report.checkpoints += 1

            try:
                report.records_out = write_records(
                    config.output.path,
                    records,
                    fmt=config.output.format,
                    columns=config.output.columns,
                    delimiter=config.output.delimiter,
                    mode=mode,
                    flush_every=config.checkpoint.every if config.checkpoint is not None else 0,
                    on_flush=on_flush if config.checkpoint is not None else None,
                )
            except IngestError as exc:
                report.error = str(exc)
        if not report.failed:
            rejects.flush()
            if config.checkpoint is not None:
                clear_checkpoint(config.checkpoint.path)

        report.records_in = self.stats.stage("read").records_out
        report.rejected = rejects.count
        if self.deduplicator is not None:
            report.duplicates_removed = self.deduplicator.removed
        if self.enricher is not None:
            report.enriched = self.enricher.stats.enriched
            report.lookup_missing = self.enricher.stats.missing
            report.lookup_dropped = self.enricher.stats.dropped
            report.lookup_reloads = self.enricher.table.reloads
            report.cache = self.enricher.cache_stats()
        if config.report.stages:
            report.stages = self.stats.to_list()

        report.duration_ms = (self.clock() - started) * 1000.0
        if config.report.path is not None:
            report.write_json(config.report.path)
        return report


def run_pipeline(
    config: PipelineConfig,
    clock: Callable[[], float] = time.perf_counter,
    resume: bool = False,
) -> RunReport:
    """Run the pipeline described by ``config`` and return its report."""
    return Pipeline(config, clock, resume).run()


def describe(config: PipelineConfig) -> str:
    """Return a short multi-line description of the configured stages."""
    lines = [f"read {config.input.path}"]
    if config.schema is not None:
        lines.append(f"validate {len(config.schema.fields)} fields (on_invalid={config.on_invalid})")
    for transform in build_transforms(config.transforms):
        lines.append(f"transform {transform.describe()}")
    if config.dedup is not None:
        lines.append(f"dedup keys={list(config.dedup.keys) or 'all'} keep={config.dedup.keep}")
    if config.enrich is not None:
        lines.append(f"enrich from {config.enrich.table} on {config.enrich.key}")
    if config.checkpoint is not None:
        lines.append(f"checkpoint every {config.checkpoint.every} records to {config.checkpoint.path}")
    lines.append(f"write {config.output.path}")
    return "\n".join(lines)


def config_summary(config: PipelineConfig) -> str:
    """Return the configuration as indented JSON (paths as strings), for ``--explain``."""
    data = {
        "input": str(config.input.path),
        "output": str(config.output.path),
        "transforms": list(config.transforms),
        "dedup": None if config.dedup is None else {"keys": list(config.dedup.keys), "keep": config.dedup.keep},
        "checkpoint": None if config.checkpoint is None else str(config.checkpoint.path),
    }
    return json.dumps(data, indent=2)
