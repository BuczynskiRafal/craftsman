"""The deploy itself.

Steps, all under the target lock::

    1. fire before_build, build and collect the artifact into a staging directory
    2. fire after_build, move the staging directory to releases/<id> (create_release)
    3. link the shared paths, fire before_activate, switch current, fire after_activate
    4. run the health check; on failure roll back to the previous release
    5. prune old releases

A failure before step 3 leaves the live release untouched. Every outcome is logged.
"""

import os
from dataclasses import dataclass, field

from . import activation, artifacts, cleanup, health, releases, rollback, shared, staging
from .clock import Clock, iso, release_id
from .errors import DeployError, HealthCheckError, ReleaseError
from .hooks import HookRegistry
from .locking import DeployLock
from .logs import EventLog, current_user


@dataclass
class DeployResult:
    release: str
    previous: str = None
    artifact: object = None
    pruned: list = field(default_factory=list)
    rolled_back: bool = False
    duration: float = 0.0


class Deployer:
    """Deploys one target. Collaborators are injectable for tests."""

    def __init__(self, target, clock=None, hooks=None, log=None, user=None):
        self.target = target
        self.layout = target.layout
        self.clock = clock or Clock()
        self.hooks = hooks if hooks is not None else HookRegistry()
        self.log = log if log is not None else EventLog(self.layout.log_file, self.clock)
        self.user = user or current_user()

    def _payload(self, release, **extra):
        payload = {"target": self.target, "layout": self.layout, "release": release}
        payload.update(extra)
        return payload

    def deploy(self):
        """Deploy the target's source as a new release and return a DeployResult."""
        self.layout.ensure()
        started = self.clock.monotonic()
        rid = release_id(self.clock.now())
        if os.path.lexists(self.layout.release_path(rid)):
            raise ReleaseError(f"release {rid} already exists; deploys are limited to one per second")
        lock = DeployLock(self.layout.lock_path, self.clock, self.target.lock_stale_after)
        with lock:
            previous = releases.current_release(self.layout)
            self.log.append("deploy_started", release=rid, target=self.target.name, user=self.user)
            try:
                artifact, path = self._build_release(rid)
                shared.link_shared(self.target, self.layout, path)
                self.hooks.fire("before_activate", **self._payload(rid))
                activation.activate(self.layout, rid)
                self.hooks.fire("after_activate", **self._payload(rid, previous=previous))
            except DeployError as exc:
                self.log.append(
                    "deploy_failed", release=rid, error=str(exc), duration=self._elapsed(started), user=self.user
                )
                raise
            result = DeployResult(rid, previous, artifact)
            if not health.check(self.target, path, self.clock, self.log):
                self._roll_back(rid, previous, started)
            result.pruned = cleanup.prune(self.layout, self.target.keep_releases, self.log)
            result.duration = self._elapsed(started)
            self.log.append(
                "deploy",
                release=rid,
                previous=previous,
                duration=result.duration,
                files=artifact.files,
                digest=artifact.digest,
                user=self.user,
            )
        return result

    def _build_release(self, rid):
        self.hooks.fire("before_build", **self._payload(rid))
        with staging.staged(self.layout) as stage:
            artifact = artifacts.build_artifact(self.target, stage, self.log)
            self.hooks.fire("after_build", **self._payload(rid, artifact=artifact))
            info = {
                "target": self.target.name,
                "created_at": iso(self.clock.now()),
                "user": self.user,
                "digest": artifact.digest,
                "files": artifact.files,
                "size": artifact.size,
            }
            path = releases.create_release(self.layout, rid, stage, info)
        return artifact, path

    def _roll_back(self, rid, previous, started):
        message = f"release {rid} failed its health check"
        if previous is None:
            self.log.append("deploy_failed", release=rid, error=message, duration=self._elapsed(started))
            raise HealthCheckError(message + "; there is no earlier release to roll back to")
        _old, now_live = rollback.rollback(self.layout, steps=1, log=self.log)
        self.hooks.fire("after_rollback", **self._payload(now_live, previous=rid))
        self.log.append("deploy_failed", release=rid, error=message, duration=self._elapsed(started))
        raise HealthCheckError(f"{message}; rolled back to {now_live}")

    def _elapsed(self, started):
        return round(self.clock.monotonic() - started, 3)


def deploy(target, clock=None, hooks=None, log=None):
    return Deployer(target, clock=clock, hooks=hooks, log=log).deploy()
