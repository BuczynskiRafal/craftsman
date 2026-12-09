"""Batch jobs: run several configured pipelines and archive their inputs.

A jobs file lists pipeline configurations::

    {"archive": "processed", "jobs": [{"name": "orders", "config": "orders.json"},
                                      {"name": "customers", "config": "customers.json"}]}

Jobs run in order. When a pipeline finishes, its input file is moved into the archive directory
so that the next batch does not pick it up again. When a pipeline fails with an
:class:`~ingestor.errors.IngestError`, the job is marked as failed, its input stays where it is
(to be retried after the problem is fixed) and the remaining jobs still run.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import PipelineConfig, load_config
from .errors import ConfigError, IngestError
from .fsutil import unique_path
from .pipeline import run_pipeline
from .report import RunReport


@dataclass(frozen=True)
class JobSpec:
    name: str
    config_path: Path


@dataclass
class JobResult:
    name: str
    status: str
    message: str = ""
    records_out: int = 0
    archived_to: str | None = None


@dataclass(frozen=True)
class JobsFile:
    jobs: tuple[JobSpec, ...]
    archive: Path | None


def load_jobs(path: str | Path) -> JobsFile:
    """Read a jobs file; relative paths are resolved against its directory."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ConfigError(f"{path}: a jobs file needs a 'jobs' list")
    specs = []
    for item in data["jobs"]:
        if not isinstance(item, dict) or not item.get("name") or not item.get("config"):
            raise ConfigError(f"{path}: every job needs a 'name' and a 'config'")
        specs.append(JobSpec(str(item["name"]), path.parent / item["config"]))
    names = [s.name for s in specs]
    if len(set(names)) != len(names):
        raise ConfigError(f"{path}: job names must be unique")
    archive = data.get("archive")
    return JobsFile(tuple(specs), path.parent / archive if archive else None)


def archive_input(path: Path, archive_dir: Path) -> Path:
    """Move ``path`` into ``archive_dir`` without overwriting an earlier file of the same name."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    target = unique_path(archive_dir, path.name)
    shutil.move(str(path), str(target))
    return target


def run_job(
    spec: JobSpec,
    archive_dir: Path | None,
    runner: Callable[[PipelineConfig], RunReport] = run_pipeline,
) -> JobResult:
    """Run one job; never raises an :class:`IngestError`, reports it in the result instead."""
    try:
        config = load_config(spec.config_path)
        report = runner(config)
    except IngestError as exc:
        return JobResult(spec.name, "failed", str(exc))
    result = JobResult(spec.name, "ok", records_out=report.records_out)
    if archive_dir is not None:
        result.archived_to = str(archive_input(config.input.path, archive_dir))
    return result


def run_jobs(
    jobs: JobsFile,
    runner: Callable[[PipelineConfig], RunReport] = run_pipeline,
) -> list[JobResult]:
    """Run every job of ``jobs`` in order and return one result per job."""
    return [run_job(spec, jobs.archive, runner) for spec in jobs.jobs]


def summary(results: list[JobResult]) -> str:
    lines = []
    for result in results:
        line = f"{result.name}: {result.status}"
        if result.status == "ok":
            line += f" ({result.records_out} records)"
        if result.message:
            line += f" - {result.message}"
        lines.append(line)
    failed = sum(1 for r in results if r.status != "ok")
    lines.append(f"{len(results) - failed} ok, {failed} failed")
    return "\n".join(lines)
