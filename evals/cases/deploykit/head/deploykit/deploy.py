"""The deploy itself.

A deploy is planned first and executed second; 'deploykit deploy --dry-run' prints the plan.

plan():
    1. fire pre_build
    2. build and collect the source into a staging directory, or inspect the archive
    3. work out the hook commands and the releases a prune would remove

execute(plan):
    4. fill releases/<id>: move the staging directory there, or unpack the archive into it
    5. write the manifest, link the shared paths, run the pre_deploy hooks
    6. fire pre_activate, switch current, fire post_activate
    7. run the health check; on failure roll back to the previous release
    8. run the post_deploy hooks and prune old releases

deploy() does both under the target lock; execute() takes the lock itself when it is called on
its own. A failure before step 6 leaves the live release untouched and removes the new release
directory. Every outcome is logged.
"""

import contextlib
import os
from dataclasses import dataclass, field

from . import (
    activation,
    archives,
    artifacts,
    cleanup,
    health,
    hookcmds,
    manifest,
    releases,
    rollback,
    shared,
    staging,
)
from .checksum import short
from .clock import release_id
from .context import context_for
from .errors import DeployError, HealthCheckError, HookError, ReleaseError
from .formatting import human_size, plural
from .hooks import HookRegistry
from .locking import DeployLock
from .targets import HOOK_PHASES
from .timing import Stopwatch


@dataclass
class DeployPlan:
    """What a deploy is going to do; produced by Deployer.plan()."""

    release: str
    previous: str
    source: str
    digest: str
    files: int
    size: int
    stage: str = None
    archive: str = None
    hooks: dict = field(default_factory=dict)
    prune: list = field(default_factory=list)

    def describe(self):
        lines = [
            f"release   {self.release}",
            f"previous  {self.previous or '-'}",
            f"source    {self.source}",
            f"artifact  {plural(self.files, 'file')}, {human_size(self.size)}, digest {short(self.digest)}",
        ]
        for phase in HOOK_PHASES:
            for command in self.hooks.get(phase, []):
                lines.append(f"{phase:<11} {command}")
        lines.append(f"prune     {', '.join(self.prune) if self.prune else 'nothing'}")
        return "\n".join(lines)


@dataclass
class DeployResult:
    release: str
    previous: str = None
    plan: DeployPlan = None
    pruned: list = field(default_factory=list)
    rolled_back: bool = False
    duration: float = 0.0
    hook_failures: list = field(default_factory=list)


class Deployer:
    """Deploys one target. Collaborators are injectable for tests."""

    def __init__(self, target, clock=None, hooks=None, log=None, user=None, options=None):
        self.ctx = context_for(target, clock=clock, log=log, user=user, options=options)
        self.target = target
        self.layout = target.layout
        self.clock = self.ctx.clock
        self.log = self.ctx.log
        self.user = self.ctx.user
        self.hooks = hooks if hooks is not None else HookRegistry()
        self.watch = None
        self._lock = None

    def deploy(self):
        """Plan and execute a deploy under the target lock; return a DeployResult."""
        with self._target_lock():
            return self.execute(self.plan())

    @contextlib.contextmanager
    def _target_lock(self):
        """Hold the target lock; a nested use (execute() inside deploy()) keeps the outer one."""
        if self._lock is not None:
            yield self._lock
            return
        lock = DeployLock(self.layout.lock_path, self.clock, self.target.lock_stale_after)
        with lock:
            self._lock = lock
            try:
                yield lock
            finally:
                self._lock = None

    def plan(self):
        """Prepare the artifact and work out what the deploy will do."""
        ctx = self.ctx
        self.layout.ensure()
        self.watch = Stopwatch(self.clock)
        rid = release_id(self.clock.now())
        if os.path.lexists(self.layout.release_path(rid)):
            raise ReleaseError(f"release {rid} already exists; deploys are limited to one per second")
        try:
            self.hooks.fire("pre_build", **ctx.payload(rid))
            if ctx.options.artifact:
                info = archives.inspect(ctx.options.artifact, self.target.strip_components)
            else:
                info = None
        except DeployError as exc:
            self._failed(rid, str(exc))
            raise
        previous = releases.current_release(self.layout)
        if info is not None:
            plan = DeployPlan(
                rid,
                previous,
                "archive:" + os.path.basename(info.path),
                info.digest,
                info.files,
                info.size,
                archive=os.path.abspath(info.path),
            )
        else:
            stage = staging.create(self.layout)
            try:
                artifact = artifacts.build_artifact(ctx, stage, rid)
                self.hooks.fire("post_build", **ctx.payload(rid, artifact=artifact))
            except DeployError as exc:
                staging.discard(stage)
                self._failed(rid, str(exc))
                raise
            except BaseException:
                staging.discard(stage)
                raise
            plan = DeployPlan(rid, previous, "source", artifact.digest, artifact.files, artifact.size, stage=stage)
        self.watch.lap("build")
        values = self._hook_values(plan)
        for phase in HOOK_PHASES:
            plan.hooks[phase] = [hookcmds.describe(h.template, values) for h in self.target.hook_commands(phase)]
        existing = releases.list_releases(self.layout) + [rid]
        plan.prune = existing[: max(len(existing) - self.target.keep_releases, 0)]
        return plan

    def discard(self, plan):
        """Throw away what plan() staged (after --dry-run, and by execute())."""
        if plan.stage is not None and os.path.lexists(plan.stage):
            staging.discard(plan.stage)

    def _hook_values(self, plan):
        """The values of the hook placeholders for ``plan``."""
        return {
            "release": plan.release,
            "release_path": os.path.relpath(self.layout.release_path(plan.release), self.layout.root),
            "target": self.target.name,
            "ref": self.ctx.options.ref,
            "message": self.ctx.options.message,
            "user": self.user,
        }

    def execute(self, plan):
        """Carry out ``plan`` under the target lock; return a DeployResult.

        What plan() staged is discarded afterwards, whether the deploy worked or not.
        """
        try:
            with self._target_lock():
                return self._execute(plan)
        finally:
            self.discard(plan)

    def _execute(self, plan):
        ctx = self.ctx
        if self.watch is None:
            self.watch = Stopwatch(self.clock)
        self.log.append(
            "deploy_started",
            release=plan.release,
            target=self.target.name,
            user=self.user,
            ref=ctx.options.ref,
            source=plan.source,
        )
        path = None
        activated = False
        try:
            path = self._install(plan)
            self.watch.lap("install")
            manifest.write(path, manifest.build(plan, ctx, self.watch))
            shared.link_shared(ctx, path)
            self._run_hooks("pre_deploy", plan, path)
            self.hooks.fire("pre_activate", **ctx.payload(plan.release))
            activation.activate(self.layout, plan.release)
            activated = True
            manifest.mark_activated(path, self.clock.now())
            self.hooks.fire("post_activate", **ctx.payload(plan.release, previous=plan.previous))
        except DeployError as exc:
            self._failed(plan.release, str(exc))
            raise
        finally:
            if path is not None and not activated:
                releases.remove_release(self.layout, plan.release)
        result = DeployResult(plan.release, plan.previous, plan)
        if not health.check(ctx, path):
            self._roll_back(plan)
        result.hook_failures = self._run_hooks("post_deploy", plan, path)
        result.pruned = cleanup.prune(self.layout, self.target.keep_releases, self.log)
        result.duration = self.watch.elapsed()
        self.log.append(
            "deploy",
            release=plan.release,
            previous=plan.previous,
            duration=result.duration,
            files=plan.files,
            digest=plan.digest,
            user=self.user,
            ref=ctx.options.ref,
        )
        return result

    def _install(self, plan):
        """Fill releases/<id> from the plan's staging directory or archive."""
        if plan.archive is None:
            return releases.create_release(self.layout, plan.release, plan.stage)
        path = self.layout.release_path(plan.release)
        if os.path.lexists(path):
            raise ReleaseError(f"release {plan.release} already exists")
        archives.extract(plan.archive, path, self.target.strip_components)
        return path

    def _run_hooks(self, phase, plan, path):
        """Run the command hooks of ``phase`` in ``path``; return the failed HookResults."""
        hooks = self.target.hook_commands(phase)
        if not hooks:
            return []
        stop = phase == "pre_deploy"
        results = hookcmds.run_hooks(
            phase,
            hooks,
            self._hook_values(plan),
            cwd=path,
            env=self.ctx.command_env(plan.release, path),
            log=self.log,
            stop_on_failure=stop,
        )
        failures = hookcmds.failed(results)
        if failures and stop:
            raise HookError(f"pre_deploy hook failed: {failures[0].error}")
        return failures

    def _roll_back(self, plan):
        message = f"release {plan.release} failed its health check"
        if plan.previous is None:
            self._failed(plan.release, message)
            raise HealthCheckError(message + "; there is no earlier release to roll back to")
        _old, now_live = rollback.rollback(self.layout, steps=1, log=self.log)
        self.hooks.fire("post_rollback", **self.ctx.payload(now_live, previous=plan.release))
        self._failed(plan.release, message)
        raise HealthCheckError(f"{message}; rolled back to {now_live}")

    def _failed(self, release, error):
        self.log.append("deploy_failed", release=release, error=error, duration=self.watch.elapsed(), user=self.user)


def deploy(target, clock=None, hooks=None, log=None, options=None):
    return Deployer(target, clock=clock, hooks=hooks, log=log, options=options).deploy()
