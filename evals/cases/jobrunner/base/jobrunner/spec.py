"""Loading jobs from a jobfile (JSON).

    {
      "defaults": {"retry": {"attempts": 2, "delay": 5}},
      "jobs": [
        {"name": "fetch", "call": "pipeline.steps:fetch", "tags": ["io"]},
        {"name": "build", "shell": "make dist VERSION={version}", "deps": ["fetch"],
         "params": {"version": "1.4"}, "timeout": 600}
      ]
    }

Every job has exactly one of ``call`` (a ``module:function`` reference) and ``shell``. See
docs/jobfile.md for every key.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any, Mapping

from jobrunner.errors import JobDefinitionError
from jobrunner.graph import Graph
from jobrunner.job import Job, JobFunc
from jobrunner.retry import NO_RETRY, policy_from_dict
from jobrunner.shell import ShellTask

JOB_KEYS = {"name", "call", "shell", "deps", "retry", "timeout", "tags", "priority", "params", "description", "cwd"}


def resolve_callable(ref: str) -> JobFunc:
    """The function named by ``module.path:attribute``."""
    module_name, sep, attr = ref.partition(":")
    if not sep or not module_name or not attr:
        raise JobDefinitionError(f"call must look like 'module:function', got {ref!r}")
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise JobDefinitionError(f"cannot import {module_name}: {exc}") from None
    target: Any = module
    for part in attr.split("."):
        try:
            target = getattr(target, part)
        except AttributeError:
            raise JobDefinitionError(f"{module_name} has no attribute {attr}") from None
    if not callable(target):
        raise JobDefinitionError(f"{ref} is not callable")
    return target


def job_from_dict(data: Mapping[str, Any], defaults: Mapping[str, Any], base_dir: Path | None = None) -> Job:
    if not isinstance(data, Mapping):
        raise JobDefinitionError("every job must be an object")
    name = data.get("name")
    where = f"job {name!r}"
    unknown = set(data) - JOB_KEYS
    if unknown:
        raise JobDefinitionError(f"{where}: unknown keys " + ", ".join(sorted(unknown)))
    if ("call" in data) == ("shell" in data):
        raise JobDefinitionError(f"{where}: needs exactly one of 'call' and 'shell'")
    if "call" in data:
        func: JobFunc = resolve_callable(str(data["call"]))
    else:
        cwd = data.get("cwd")
        if cwd is not None and base_dir is not None:
            cwd = str((base_dir / cwd).resolve())
        func = ShellTask.from_string(str(data["shell"]), cwd=cwd)
    deps = data.get("deps", [])
    tags = data.get("tags", [])
    if not isinstance(deps, list) or not isinstance(tags, list):
        raise JobDefinitionError(f"{where}: deps and tags must be lists")
    timeout = data.get("timeout", defaults.get("timeout"))
    return Job(
        name=str(name) if name is not None else "",
        func=func,
        deps=tuple(str(d) for d in deps),
        retry=policy_from_dict(data.get("retry"), policy_from_dict(defaults.get("retry"), NO_RETRY)),
        timeout=float(timeout) if timeout is not None else None,
        tags=frozenset(str(t) for t in tags),
        priority=int(data.get("priority", 0)),
        params=dict(data.get("params", {})),
        description=str(data.get("description", "")),
    )


def graph_from_dict(data: Mapping[str, Any], base_dir: Path | None = None) -> Graph:
    if not isinstance(data, Mapping) or not isinstance(data.get("jobs"), list):
        raise JobDefinitionError("a jobfile is an object with a 'jobs' list")
    defaults = data.get("defaults", {})
    if not isinstance(defaults, Mapping):
        raise JobDefinitionError("'defaults' must be an object")
    graph = Graph(job_from_dict(item, defaults, base_dir) for item in data["jobs"])
    graph.validate()
    return graph


def load_jobfile(path: Path) -> Graph:
    """The validated graph of the jobfile at ``path``."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise JobDefinitionError(f"jobfile not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise JobDefinitionError(f"{path}: invalid JSON: {exc}") from None
    return graph_from_dict(data, Path(path).resolve().parent)
