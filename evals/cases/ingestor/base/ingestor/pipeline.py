"""The configured pipeline: read, validate, transform, deduplicate, enrich, write.

Stages run in that fixed order. Each stage receives the records of the previous one in input
order and keeps that order.
"""

from __future__ import annotations

import json
import time
from typing import Callable

from . import record as rec
from .config import PipelineConfig
from .dedup import deduplicate_with_count
from .enrich import Enricher
from .fsutil import atomic_writer
from .lookup import LookupTable
from .readers import ReaderOptions, read_records
from .report import RunReport
from .transforms import apply_transforms, build_transforms
from .validate import Reject, validate_records
from .writers import dumps, write_records


def reader_options(config: PipelineConfig) -> ReaderOptions:
    return ReaderOptions(
        encoding=config.input.encoding,
        delimiter=config.input.delimiter,
        on_error=config.input.on_error,
    )


def build_enricher(config: PipelineConfig) -> Enricher | None:
    if config.enrich is None:
        return None
    settings = config.enrich
    table = LookupTable(settings.table, settings.table_key)
    return Enricher(
        table,
        settings.key,
        fields=settings.fields,
        prefix=settings.prefix,
        on_missing=settings.on_missing,
        cache_size=settings.cache_size,
    )


def write_rejects(path, rejects: list[Reject]) -> None:
    with atomic_writer(path) as handle:
        for reject in rejects:
            handle.write(dumps(reject.to_dict()))
            handle.write("\n")


class Pipeline:
    def __init__(self, config: PipelineConfig, clock: Callable[[], float] = time.perf_counter) -> None:
        self.config = config
        self.clock = clock
        self.transforms = build_transforms(config.transforms)
        self.enricher = build_enricher(config)

    def run(self) -> RunReport:
        config = self.config
        started = self.clock()
        report = RunReport(input_path=str(config.input.path), output_path=str(config.output.path))

        records = read_records(config.input.path, config.input.format, reader_options(config))
        report.records_in = len(records)

        rejects: list[Reject] = []
        if config.schema is not None:
            result = validate_records(records, config.schema, config.on_invalid)
            records, rejects = result.valid, result.rejects
            report.rejected = len(rejects)

        records = apply_transforms(records, self.transforms)

        if config.dedup is not None:
            deduped = deduplicate_with_count(records, config.dedup.keys or None, config.dedup.keep)
            records = deduped.records
            report.duplicates_removed = deduped.removed

        if self.enricher is not None:
            records = self.enricher.enrich_all(records)
            report.enriched = self.enricher.stats.enriched
            report.lookup_missing = self.enricher.stats.missing
            report.lookup_dropped = self.enricher.stats.dropped
            report.cache = self.enricher.cache_stats()

        if config.report.sample:
            report.sample = [rec.copy_record(r) for r in records[: config.report.sample]]

        report.records_out = write_records(
            config.output.path,
            records,
            fmt=config.output.format,
            columns=config.output.columns,
            delimiter=config.output.delimiter,
        )
        if config.rejects is not None:
            write_rejects(config.rejects, rejects)

        report.duration_ms = (self.clock() - started) * 1000.0
        if config.report.path is not None:
            report.write_json(config.report.path)
        return report


def run_pipeline(config: PipelineConfig, clock: Callable[[], float] = time.perf_counter) -> RunReport:
    """Run the pipeline described by ``config`` and return its report."""
    return Pipeline(config, clock).run()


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
    lines.append(f"write {config.output.path}")
    return "\n".join(lines)


def config_summary(config: PipelineConfig) -> str:
    """Return the configuration as indented JSON (paths as strings), for ``--explain``."""
    data = {
        "input": str(config.input.path),
        "output": str(config.output.path),
        "transforms": list(config.transforms),
        "dedup": None if config.dedup is None else {"keys": list(config.dedup.keys), "keep": config.dedup.keep},
    }
    return json.dumps(data, indent=2)
