"""Health checks of a freshly activated release."""

from . import shell
from .errors import CommandError


def check(ctx, release_path):
    """Run the target's health check against ``release_path``; True when it passes.

    A target without a health check always passes. Failed attempts are logged as
    health_failed events; between attempts the clock sleeps ``interval`` seconds.
    """
    hc = ctx.target.healthcheck
    if hc is None:
        return True
    release = _release_of(release_path)
    env = ctx.command_env(release, release_path)
    attempts = hc.retries + 1
    for attempt in range(1, attempts + 1):
        try:
            shell.run(hc.command, cwd=release_path, env=env, timeout=hc.timeout)
            return True
        except CommandError as exc:
            ctx.log.append("health_failed", release=release, attempt=attempt, error=str(exc)[:500])
            if attempt < attempts:
                ctx.clock.sleep(hc.interval)
    return False


def _release_of(release_path):
    return release_path.rstrip("/").rsplit("/", 1)[-1]
