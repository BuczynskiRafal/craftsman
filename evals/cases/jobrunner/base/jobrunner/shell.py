"""Jobs that run an external command.

The command is a list of arguments, never a shell string: a jobfile entry ``"shell": "make
dist"`` is split with :func:`shlex.split` once, when the jobfile is loaded, and ``{param}``
placeholders are filled per argument, so a parameter value can never become a second argument
or a shell construct.
"""

from __future__ import annotations

import shlex
import subprocess
from typing import Any, Mapping, Sequence

from jobrunner.errors import JobDefinitionError, JobFailed


class ShellTask:
    """A callable job function that runs ``argv`` and returns its standard output (stripped)."""

    def __init__(self, argv: Sequence[str], cwd: str | None = None, env: Mapping[str, str] | None = None) -> None:
        if not argv:
            raise JobDefinitionError("shell: empty command")
        self.argv = list(argv)
        self.cwd = cwd
        self.env = dict(env) if env is not None else None

    @classmethod
    def from_string(cls, command: str, **kwargs: Any) -> "ShellTask":
        try:
            return cls(shlex.split(command), **kwargs)
        except ValueError as exc:
            raise JobDefinitionError(f"shell: {exc}") from None

    def render(self, params: Mapping[str, Any]) -> list[str]:
        """The argument list with ``{name}`` placeholders replaced by ``params``."""
        try:
            return [arg.format_map({k: str(v) for k, v in params.items()}) for arg in self.argv]
        except KeyError as exc:
            raise JobFailed(f"missing parameter {exc.args[0]}") from None

    def __call__(self, ctx: Any) -> str:
        argv = self.render(ctx.params)
        try:
            done = subprocess.run(
                argv,
                cwd=self.cwd,
                env=self.env,
                capture_output=True,
                text=True,
                timeout=ctx.timeout,
                check=False,
            )
        except FileNotFoundError:
            raise JobFailed(f"command not found: {argv[0]}") from None
        except subprocess.TimeoutExpired:
            raise JobFailed(f"timed out after {ctx.timeout}s") from None
        if done.returncode != 0:
            tail = (done.stderr or "").strip().splitlines()[-1:] or [""]
            raise JobFailed(f"exit status {done.returncode}: {tail[0]}".rstrip(": "))
        return done.stdout.strip()

    def __repr__(self) -> str:
        return f"ShellTask({shlex.join(self.argv)!r})"
