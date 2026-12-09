"""Pipeline configuration.

A pipeline is described by a JSON file; relative paths are resolved against the directory of
that file::

    {
      "input": {"path": "orders.csv", "on_error": "fail"},
      "schema": "orders.schema.json",
      "on_invalid": "reject",
      "transforms": [{"op": "strip", "fields": ["email"]}],
      "dedup": {"keys": ["order_id"], "keep": "last"},
      "enrich": {"table": "customers.csv", "table_key": "id", "key": "customer_id",
                 "fields": ["name", "tier"], "prefix": "customer_", "on_missing": "keep",
                 "refresh_seconds": 300},
      "output": {"path": "out/orders.jsonl"},
      "rejects": "out/rejects.jsonl",
      "report": {"path": "out/report.json", "sample": 5, "stages": true},
      "checkpoint": {"path": "out/orders.checkpoint", "every": 10000}
    }

Only ``input`` and ``output`` are required.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .dedup import KEEP
from .enrich import ON_MISSING
from .errors import ConfigError
from .readers.base import FORMATS, ON_ERROR
from .schema import Schema, load_schema, schema_from_dict
from .validate import ON_INVALID
from .writers.base import COLUMN_MODES

_TOP_KEYS = {
    "input",
    "schema",
    "on_invalid",
    "transforms",
    "dedup",
    "enrich",
    "output",
    "rejects",
    "report",
    "checkpoint",
}


@dataclass(frozen=True)
class InputConfig:
    path: Path
    format: str | None = None
    delimiter: str | None = None
    encoding: str = "utf-8"
    on_error: str = "fail"


@dataclass(frozen=True)
class OutputConfig:
    path: Path
    format: str | None = None
    columns: Any = "first"
    delimiter: str = ","


@dataclass(frozen=True)
class DedupConfig:
    keys: tuple[str, ...] = ()
    keep: str = "last"


@dataclass(frozen=True)
class EnrichConfig:
    table: Path
    table_key: str
    key: str
    fields: tuple[str, ...] = ()
    prefix: str = ""
    on_missing: str = "keep"
    cache_size: int = 1024
    refresh_seconds: float = 0


@dataclass(frozen=True)
class ReportConfig:
    path: Path | None = None
    sample: int = 0
    stages: bool = True


@dataclass(frozen=True)
class CheckpointConfig:
    path: Path
    every: int = 10000


@dataclass(frozen=True)
class PipelineConfig:
    input: InputConfig
    output: OutputConfig
    schema: Schema | None = None
    on_invalid: str = "reject"
    transforms: tuple[dict, ...] = ()
    dedup: DedupConfig | None = None
    enrich: EnrichConfig | None = None
    rejects: Path | None = None
    report: ReportConfig = field(default_factory=ReportConfig)
    checkpoint: CheckpointConfig | None = None
    base_dir: Path = Path(".")


def _section(data: dict, key: str, required: bool = False) -> dict | None:
    value = data.get(key)
    if value is None:
        if required:
            raise ConfigError(f"missing section {key!r}")
        return None
    if not isinstance(value, dict):
        raise ConfigError(f"section {key!r} must be an object")
    return value


def _path(value: Any, base_dir: Path, what: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{what} must be a non-empty path")
    path = Path(value)
    return path if path.is_absolute() else base_dir / path


def _choice(value: Any, allowed: tuple, what: str) -> Any:
    if value not in allowed:
        raise ConfigError(f"{what} must be one of {', '.join(map(str, allowed))}, not {value!r}")
    return value


def _int(value: Any, what: str, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ConfigError(f"{what} must be an integer >= {minimum}, not {value!r}")
    return value


def _seconds(value: Any, what: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise ConfigError(f"{what} must be a number of seconds >= 0, not {value!r}")
    return float(value)


def _bool(value: Any, what: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{what} must be true or false, not {value!r}")
    return value


def _strings(value: Any, what: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{what} must be a list of field names")
    return tuple(value)


def _input(data: dict, base_dir: Path) -> InputConfig:
    section = _section(data, "input", required=True)
    fmt = section.get("format")
    if fmt is not None:
        _choice(fmt, FORMATS, "input.format")
    return InputConfig(
        path=_path(section.get("path"), base_dir, "input.path"),
        format=fmt,
        delimiter=section.get("delimiter"),
        encoding=section.get("encoding", "utf-8"),
        on_error=_choice(section.get("on_error", "fail"), ON_ERROR, "input.on_error"),
    )


def _output(data: dict, base_dir: Path) -> OutputConfig:
    section = _section(data, "output", required=True)
    columns = section.get("columns", "first")
    if isinstance(columns, list):
        columns = _strings(columns, "output.columns")
    else:
        _choice(columns, COLUMN_MODES, "output.columns")
    return OutputConfig(
        path=_path(section.get("path"), base_dir, "output.path"),
        format=section.get("format"),
        columns=columns,
        delimiter=section.get("delimiter", ","),
    )


def _schema(data: dict, base_dir: Path) -> Schema | None:
    value = data.get("schema")
    if value is None:
        return None
    if isinstance(value, dict):
        return schema_from_dict(value)
    return load_schema(_path(value, base_dir, "schema"))


def _dedup(data: dict) -> DedupConfig | None:
    section = _section(data, "dedup")
    if section is None:
        return None
    keys = _strings(section["keys"], "dedup.keys") if "keys" in section else ()
    return DedupConfig(keys=keys, keep=_choice(section.get("keep", "last"), KEEP, "dedup.keep"))


def _enrich(data: dict, base_dir: Path) -> EnrichConfig | None:
    section = _section(data, "enrich")
    if section is None:
        return None
    for key in ("table", "table_key", "key"):
        if key not in section:
            raise ConfigError(f"enrich.{key} is required")
    return EnrichConfig(
        table=_path(section["table"], base_dir, "enrich.table"),
        table_key=section["table_key"],
        key=section["key"],
        fields=_strings(section["fields"], "enrich.fields") if "fields" in section else (),
        prefix=section.get("prefix", ""),
        on_missing=_choice(section.get("on_missing", "keep"), ON_MISSING, "enrich.on_missing"),
        cache_size=_int(section.get("cache_size", 1024), "enrich.cache_size"),
        refresh_seconds=_seconds(section.get("refresh_seconds", 0), "enrich.refresh_seconds"),
    )


def _report(data: dict, base_dir: Path) -> ReportConfig:
    section = _section(data, "report") or {}
    path = section.get("path")
    return ReportConfig(
        path=_path(path, base_dir, "report.path") if path is not None else None,
        sample=_int(section.get("sample", 0), "report.sample"),
        stages=_bool(section.get("stages", True), "report.stages"),
    )


def _checkpoint(data: dict, base_dir: Path) -> CheckpointConfig | None:
    section = _section(data, "checkpoint")
    if section is None:
        return None
    return CheckpointConfig(
        path=_path(section.get("path"), base_dir, "checkpoint.path"),
        every=_int(section.get("every", 10000), "checkpoint.every", minimum=1),
    )


def _check_consistency(config: PipelineConfig) -> PipelineConfig:
    if config.checkpoint is not None and config.dedup is not None:
        raise ConfigError(
            "checkpoint cannot be combined with dedup: the keys seen before a checkpoint are not "
            "saved, and with keep=last nothing is written before the whole input has been read"
        )
    if config.checkpoint is not None and config.schema is not None and config.schema.unique_fields():
        raise ConfigError(
            "checkpoint cannot be combined with unique schema fields: the values seen before a "
            "checkpoint are not saved"
        )
    if config.checkpoint is not None and config.output.columns == "union":
        raise ConfigError("checkpoint cannot be combined with output.columns=union")
    return config


def config_from_dict(data: Any, base_dir: str | Path = ".") -> PipelineConfig:
    """Build a :class:`PipelineConfig` from its JSON form."""
    if not isinstance(data, dict):
        raise ConfigError("a pipeline configuration must be a JSON object")
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise ConfigError(f"unknown configuration keys: {sorted(unknown)}")
    base_dir = Path(base_dir)
    transforms = data.get("transforms", [])
    if not isinstance(transforms, list):
        raise ConfigError("transforms must be a list")
    rejects = data.get("rejects")
    config = PipelineConfig(
        input=_input(data, base_dir),
        output=_output(data, base_dir),
        schema=_schema(data, base_dir),
        on_invalid=_choice(data.get("on_invalid", "reject"), ON_INVALID, "on_invalid"),
        transforms=tuple(transforms),
        dedup=_dedup(data),
        enrich=_enrich(data, base_dir),
        rejects=_path(rejects, base_dir, "rejects") if rejects is not None else None,
        report=_report(data, base_dir),
        checkpoint=_checkpoint(data, base_dir),
        base_dir=base_dir,
    )
    return _check_consistency(config)


def load_config(path: str | Path) -> PipelineConfig:
    """Read a pipeline configuration file."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from None
    return config_from_dict(data, path.parent)
