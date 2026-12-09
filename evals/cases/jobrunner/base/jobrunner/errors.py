"""Exception hierarchy of jobrunner.

Every error the library raises on purpose derives from :class:`JobRunnerError`, so the CLI can
catch one type and map it to an exit code (see ``cli.EXIT_CODES``). A job's own exceptions are
never wrapped: the executor records them on the job's result and the run goes on.
"""

from __future__ import annotations


class JobRunnerError(Exception):
    """Base class of every error raised by jobrunner itself."""


class JobDefinitionError(JobRunnerError):
    """A job or a jobfile is malformed: bad name, unknown dependency, bad retry settings."""


class CycleError(JobDefinitionError):
    """The dependencies of some jobs form a cycle."""

    def __init__(self, names: list[str]) -> None:
        self.names = list(names)
        super().__init__("dependency cycle between: " + ", ".join(self.names))


class BlockedError(JobRunnerError):
    """Some jobs can never start because a dependency is neither done nor part of the run."""

    def __init__(self, names: list[str]) -> None:
        self.names = list(names)
        super().__init__("blocked jobs (a dependency is not selected and not done): " + ", ".join(self.names))


class SelectionError(JobRunnerError):
    """A job name or tag given on the command line does not exist."""


class StateFileError(JobRunnerError):
    """The state file cannot be read or has an unknown format."""


class StoreError(JobRunnerError):
    """A run record in the result store cannot be read."""


class LockedError(JobRunnerError):
    """Another run holds the run lock."""


class HookError(JobRunnerError):
    """A hook failed while hooks are strict."""

    def __init__(self, event: str, handler: str, cause: BaseException) -> None:
        self.event = event
        self.handler = handler
        self.cause = cause
        super().__init__(f"hook {handler} failed on {event}: {cause!r}")


class ConfigError(JobRunnerError):
    """The configuration file or an environment variable has an invalid value."""


class JobFailed(Exception):
    """Raised by built-in tasks (shell commands) to fail a job with a short message.

    It is not a JobRunnerError on purpose: it is a job's own failure and ends up on the job's result.
    """
