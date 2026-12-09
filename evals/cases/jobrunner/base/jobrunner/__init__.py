"""jobrunner: run jobs with dependencies, retries, hooks, metrics and a persistent state.

The public API is re-exported here; everything else is internal and may change.
"""

from jobrunner.clock import Clock, FakeClock, SystemClock
from jobrunner.config import Config, load_config
from jobrunner.context import JobContext
from jobrunner.errors import (
    BlockedError,
    CycleError,
    HookError,
    JobDefinitionError,
    JobFailed,
    JobRunnerError,
    LockedError,
)
from jobrunner.executor import SequentialExecutor
from jobrunner.graph import Graph
from jobrunner.hooks import HookManager
from jobrunner.job import Job, make_job
from jobrunner.registry import Registry
from jobrunner.result import JobResult
from jobrunner.retry import RetryPolicy
from jobrunner.runner import RunOutcome, Runner
from jobrunner.status import Status

__version__ = "1.6.0"

__all__ = [
    "BlockedError",
    "Clock",
    "Config",
    "CycleError",
    "FakeClock",
    "Graph",
    "HookError",
    "HookManager",
    "Job",
    "JobContext",
    "JobDefinitionError",
    "JobFailed",
    "JobResult",
    "JobRunnerError",
    "LockedError",
    "Registry",
    "RetryPolicy",
    "RunOutcome",
    "Runner",
    "SequentialExecutor",
    "Status",
    "SystemClock",
    "load_config",
    "make_job",
]
