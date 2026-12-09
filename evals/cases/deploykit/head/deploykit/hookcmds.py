"""Command hooks: per-target commands run before and after a release goes live.

Configured as command line templates under "hooks" in deploykit.json::

    "hooks": {
      "pre_deploy": ["bin/migrate --release {release}", {"command": "bin/warm-cache", "timeout": 60}],
      "post_deploy": ["bin/notify --channel ops 'deployed {release} ({ref})'"]
    }

pre_deploy hooks run in the new release directory after the shared links are in place and
before it is activated; the first one that fails stops the deploy and the live release stays
as it was. post_deploy hooks run after activation and the health check; a failure is reported
and logged, the remaining hooks still run, and the deploy counts as successful.
"""

import shlex
from dataclasses import dataclass

from . import shell, templating
from .errors import CommandError

SHELL_SYNTAX = ("|", "&", ";", ">", "<", "$(", "`")


@dataclass(frozen=True)
class HookResult:
    phase: str
    template: str
    argv: tuple
    ok: bool
    output: str = ""
    error: str = ""


def uses_shell(template):
    """True for templates with pipes, redirections, && or command substitution."""
    words = shlex.split(template)
    return any(any(token in word for token in SHELL_SYNTAX) for word in words) or any(
        token in template for token in ("$(", "`")
    )


def command_for(template, values):
    """The argument list that runs ``template`` with ``values`` filled in."""
    if uses_shell(template):
        return _shell_command(template, values)
    return _argv_command(template, values)


def _argv_command(template, values):
    """Split first, then fill in: a value with spaces or quotes stays one argument."""
    return [templating.render(word, values) for word in shlex.split(template)]


def describe(template, values):
    """The command as it would run, for --dry-run and the log."""
    return shell.quote_for_log(command_for(template, values))


def _shell_command(template, values):
    """Templates using shell syntax are handed to /bin/sh as one command line.

    The template itself comes from the config; every value is quoted for the shell, so a
    --message or --ref with spaces, quotes or ';' arrives as one word and runs nothing.
    """
    return ["/bin/sh", "-c", templating.render(template, values, quote=shlex.quote)]


def run_hooks(phase, hooks, values, cwd, env, log=None, stop_on_failure=True):
    """Run ``hooks`` (HookCommands) in order and return their HookResults.

    With ``stop_on_failure`` the first failing hook ends the run (its result is the last one);
    otherwise every hook runs.
    """
    results = []
    for hook in hooks:
        argv = command_for(hook.template, values)
        if log is not None:
            log.append("hook", phase=phase, command=shell.quote_for_log(argv))
        try:
            done = shell.run(argv, cwd=cwd, env=env, timeout=hook.timeout)
        except CommandError as exc:
            result = HookResult(phase, hook.template, tuple(argv), False, exc.output, str(exc).splitlines()[0])
            if log is not None:
                log.append("hook_failed", phase=phase, command=shell.quote_for_log(argv), error=result.error)
            results.append(result)
            if stop_on_failure:
                break
            continue
        results.append(HookResult(phase, hook.template, tuple(argv), True, done.output))
    return results


def failed(results):
    return [r for r in results if not r.ok]
