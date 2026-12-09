"""DeployContext: what every step of a deploy needs, passed as one object.

Steps used to take (target, layout, clock, log) one by one; with the deploy options and the
user added that became unwieldy. A step now takes ``ctx`` and reads what it needs.
"""

from dataclasses import dataclass, field

from .clock import Clock
from .logs import EventLog, current_user

ENV_PREFIX = "DEPLOYKIT_"


@dataclass(frozen=True)
class DeployOptions:
    """Per-invocation options of 'deploykit deploy'.

    ``artifact`` is the path of a .tar, .tar.gz, .tgz or .zip archive to deploy instead of
    building the target's source; ``ref`` and ``message`` are free text recorded in the
    manifest and the log (CI usually passes the branch and the commit subject).
    """

    dry_run: bool = False
    artifact: str = None
    ref: str = ""
    message: str = ""


@dataclass
class DeployContext:
    target: object
    clock: Clock = field(default_factory=Clock)
    log: EventLog = None
    user: str = ""
    options: DeployOptions = field(default_factory=DeployOptions)

    def __post_init__(self):
        if self.log is None:
            self.log = EventLog(self.layout.log_file, self.clock)
        if not self.user:
            self.user = current_user()

    @property
    def layout(self):
        return self.target.layout

    @property
    def name(self):
        return self.target.name

    def payload(self, release, **extra):
        """Keyword arguments for plugin callbacks (see hooks.py)."""
        payload = {"target": self.target, "layout": self.layout, "release": release, "options": self.options}
        payload.update(extra)
        return payload

    def command_env(self, release=None, release_path=None):
        """Environment for every command deploykit runs: the target's env plus DEPLOYKIT_*."""
        env = dict(self.target.env)
        env[ENV_PREFIX + "TARGET"] = self.target.name
        env[ENV_PREFIX + "USER"] = self.user
        if self.options.ref:
            env[ENV_PREFIX + "REF"] = self.options.ref
        if release:
            env[ENV_PREFIX + "RELEASE"] = release
        if release_path:
            env[ENV_PREFIX + "RELEASE_PATH"] = release_path
        return env


def context_for(target, clock=None, log=None, user=None, options=None):
    return DeployContext(
        target=target,
        clock=clock or Clock(),
        log=log,
        user=user or "",
        options=options or DeployOptions(),
    )
