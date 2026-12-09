"""Running external commands.

run() takes an argument list and returns a CommandResult with the combined output.
quote_for_log() renders an argument list for a log line.
"""

import os
import shlex
import subprocess
from dataclasses import dataclass

from .errors import CommandError

DEFAULT_TIMEOUT = 600


@dataclass(frozen=True)
class CommandResult:
    argv: tuple
    returncode: int
    output: str

    @property
    def ok(self):
        return self.returncode == 0


def merged_env(extra=None):
    """The environment of this process with ``extra`` on top (values made strings)."""
    env = dict(os.environ)
    for key, value in (extra or {}).items():
        env[str(key)] = str(value)
    return env


def run(argv, cwd=None, env=None, timeout=DEFAULT_TIMEOUT, check=True):
    """Run ``argv`` and return a CommandResult with stdout and stderr interleaved.

    ``env`` is added to the inherited environment. With ``check`` a non-zero status raises
    CommandError; a command that cannot start or exceeds ``timeout`` seconds always raises it.
    """
    if isinstance(argv, str):
        raise TypeError("run() takes an argument list, not a command string")
    argv = [str(part) for part in argv]
    if not argv:
        raise ValueError("empty command")
    try:
        done = subprocess.run(
            argv,
            cwd=cwd,
            env=merged_env(env),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        raise CommandError(argv, None, "executable not found") from None
    except PermissionError:
        raise CommandError(argv, None, "permission denied") from None
    except subprocess.TimeoutExpired as exc:
        output = exc.output.decode("utf-8", "replace") if exc.output else ""
        raise CommandError(argv, None, f"timed out after {timeout}s\n{output}") from None
    output = done.stdout.decode("utf-8", "replace")
    result = CommandResult(tuple(argv), done.returncode, output)
    if check and not result.ok:
        raise CommandError(argv, done.returncode, output)
    return result


def quote_for_log(argv):
    """A copy-pasteable rendering of ``argv`` for log lines and --verbose output."""
    return shlex.join(str(part) for part in argv)
