"""The Target model: everything deploykit needs to know about one deploy destination."""

import shlex
from dataclasses import dataclass, field

from . import templating
from .errors import ConfigError
from .paths import Layout, safe_join

DEFAULT_KEEP = 5
DEFAULT_LOCK_STALE_AFTER = 3600
DEFAULT_HOOK_TIMEOUT = 300

HOOK_PHASES = ("pre_deploy", "post_deploy")
HOOK_PLACEHOLDERS = ("release", "release_path", "target", "ref", "message", "user")


@dataclass(frozen=True)
class HookCommand:
    """One command hook: a command line template run in the new release directory."""

    template: str
    timeout: float = DEFAULT_HOOK_TIMEOUT

    @classmethod
    def from_config(cls, data, where):
        if isinstance(data, str):
            data = {"command": data}
        if not isinstance(data, dict) or not isinstance(data.get("command"), str) or not data["command"].strip():
            raise ConfigError(f"{where}: a hook is a command string or an object with a 'command' string")
        template = data["command"]
        try:
            words = shlex.split(template)
        except ValueError as exc:
            raise ConfigError(f"{where}: cannot parse hook {template!r}: {exc}") from None
        if not words:
            raise ConfigError(f"{where}: empty hook command")
        unknown = [name for name in templating.placeholders(template) if name not in HOOK_PLACEHOLDERS]
        if unknown:
            raise ConfigError(
                f"{where}: unknown placeholder(s) {', '.join(unknown)} in {template!r}; "
                f"known: {', '.join(HOOK_PLACEHOLDERS)}"
            )
        timeout = _number(data.get("timeout", DEFAULT_HOOK_TIMEOUT), f"{where}: timeout")
        return cls(template, timeout)


@dataclass(frozen=True)
class HealthCheck:
    """A command that must exit 0 once the new release is live.

    It is tried ``retries`` + 1 times, ``interval`` seconds apart, each attempt limited to
    ``timeout`` seconds.
    """

    command: tuple
    retries: int = 2
    interval: float = 2.0
    timeout: float = 30.0

    @classmethod
    def from_dict(cls, data, where):
        if isinstance(data, list):
            data = {"command": data}
        if not isinstance(data, dict):
            raise ConfigError(f"{where}: healthcheck must be a list or an object")
        command = data.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(p, str) for p in command):
            raise ConfigError(f"{where}: healthcheck.command must be a non-empty list of strings")
        retries = _int(data.get("retries", 2), f"{where}: healthcheck.retries", minimum=0)
        interval = _number(data.get("interval", 2.0), f"{where}: healthcheck.interval")
        timeout = _number(data.get("timeout", 30.0), f"{where}: healthcheck.timeout")
        return cls(tuple(command), retries, interval, timeout)


@dataclass(frozen=True)
class Target:
    name: str
    root: str
    source: str
    build: tuple = ()
    exclude: tuple = ()
    keep_releases: int = DEFAULT_KEEP
    shared: tuple = ()
    healthcheck: HealthCheck = None
    env: dict = field(default_factory=dict)
    plugins: tuple = ()
    lock_stale_after: int = DEFAULT_LOCK_STALE_AFTER
    hooks: dict = field(default_factory=dict)
    strip_components: int = 0

    @property
    def layout(self):
        return Layout(self.root)

    def hook_commands(self, phase):
        """The HookCommands of ``phase`` ("pre_deploy" or "post_deploy"), in config order."""
        if phase not in HOOK_PHASES:
            raise ValueError(f"unknown hook phase {phase!r}")
        return self.hooks.get(phase, ())

    def describe(self):
        lines = [
            f"target {self.name}",
            f"  root:     {self.root}",
            f"  source:   {self.source}",
            f"  keep:     {self.keep_releases}",
        ]
        if self.build:
            lines.append(f"  build:    {' '.join(self.build)}")
        if self.shared:
            lines.append(f"  shared:   {', '.join(self.shared)}")
        if self.healthcheck:
            lines.append(f"  health:   {' '.join(self.healthcheck.command)}")
        if self.plugins:
            lines.append(f"  plugins:  {', '.join(self.plugins)}")
        for phase in HOOK_PHASES:
            for hook in self.hook_commands(phase):
                lines.append(f"  {phase}: {hook.template}")
        if self.strip_components:
            lines.append(f"  strip:    {self.strip_components} leading archive component(s)")
        return "\n".join(lines)


def _int(value, where, minimum=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{where} must be an integer")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{where} must be at least {minimum}")
    return value


def _number(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ConfigError(f"{where} must be a non-negative number")
    return float(value)


def _str_list(value, where):
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{where} must be a list of strings")
    return tuple(value)


def _shared_names(value, where):
    names = _str_list(value, where)
    for name in names:
        try:
            inside = safe_join("/release", name)
        except ValueError:
            inside = None
        if inside in (None, "/release"):
            raise ConfigError(f"{where}: shared path {name!r} must be relative and stay inside the release")
    return names


def _hooks(value, where):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"{where} must be an object with 'pre_deploy' and/or 'post_deploy' lists")
    unknown = set(value) - set(HOOK_PHASES)
    if unknown:
        raise ConfigError(f"{where}: unknown hook phase(s) {', '.join(sorted(unknown))}")
    hooks = {}
    for phase in HOOK_PHASES:
        entries = value.get(phase, [])
        if not isinstance(entries, list):
            raise ConfigError(f"{where}.{phase} must be a list")
        hooks[phase] = tuple(HookCommand.from_config(entry, f"{where}.{phase}[{i}]") for i, entry in enumerate(entries))
    return hooks


def target_from_dict(name, data, resolve):
    """Build a Target from its config section; ``resolve`` turns config paths into absolute ones."""
    where = f"target {name!r}"
    if not isinstance(data, dict):
        raise ConfigError(f"{where} must be an object")
    for key in ("root", "source"):
        if not isinstance(data.get(key), str) or not data[key]:
            raise ConfigError(f"{where}: '{key}' is required")
    env = data.get("env", {})
    if not isinstance(env, dict) or not all(isinstance(k, str) for k in env):
        raise ConfigError(f"{where}: env must be an object")
    health = data.get("healthcheck")
    return Target(
        name=name,
        root=resolve(data["root"]),
        source=resolve(data["source"]),
        build=_str_list(data.get("build"), f"{where}: build"),
        exclude=_str_list(data.get("exclude"), f"{where}: exclude"),
        keep_releases=_int(data.get("keep_releases", DEFAULT_KEEP), f"{where}: keep_releases", minimum=1),
        shared=_shared_names(data.get("shared"), f"{where}: shared"),
        healthcheck=HealthCheck.from_dict(health, where) if health is not None else None,
        env={k: str(v) for k, v in env.items()},
        plugins=_str_list(data.get("plugins"), f"{where}: plugins"),
        lock_stale_after=_int(
            data.get("lock_stale_after", DEFAULT_LOCK_STALE_AFTER), f"{where}: lock_stale_after", minimum=60
        ),
        hooks=_hooks(data.get("hooks"), f"{where}: hooks"),
        strip_components=_int(data.get("strip_components", 0), f"{where}: strip_components", minimum=0),
    )
