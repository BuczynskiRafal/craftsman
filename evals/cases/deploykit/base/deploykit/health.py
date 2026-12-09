"""Health checks of a freshly activated release."""

from . import shell
from .errors import CommandError


def check(target, release_path, clock, log=None):
    """Run the target's health check against ``release_path``; True when it passes.

    A target without a health check always passes. Failed attempts are logged as
    health_failed events; between attempts the clock sleeps ``interval`` seconds.
    """
    hc = target.healthcheck
    if hc is None:
        return True
    attempts = hc.retries + 1
    for attempt in range(1, attempts + 1):
        try:
            shell.run(hc.command, cwd=release_path, env=target.env, timeout=hc.timeout)
            return True
        except CommandError as exc:
            if log is not None:
                log.append("health_failed", release=_release_of(release_path), attempt=attempt, error=str(exc)[:500])
            if attempt < attempts:
                clock.sleep(hc.interval)
    return False


def _release_of(release_path):
    return release_path.rstrip("/").rsplit("/", 1)[-1]
