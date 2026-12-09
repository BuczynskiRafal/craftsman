"""Loading deploykit.json.

The file holds an optional "defaults" object, merged under every target, and a "targets"
object keyed by target name::

    {
      "defaults": {"keep_releases": 5, "env": {"APP_ENV": "production"}},
      "targets": {
        "web": {
          "root": "/srv/web",
          "source": ".",
          "build": ["make", "dist"],
          "hooks": {"pre_deploy": ["bin/migrate --release {release}"]}
        }
      }
    }

Relative paths are relative to the directory of the configuration file.
"""

import json
import os

from .errors import ConfigError
from .targets import target_from_dict

DEFAULT_NAME = "deploykit.json"
ENV_VAR = "DEPLOYKIT_CONFIG"
KNOWN_DEFAULTS = {
    "keep_releases",
    "env",
    "exclude",
    "shared",
    "plugins",
    "lock_stale_after",
    "healthcheck",
    "hooks",
    "strip_components",
}


class Config:
    def __init__(self, path, targets):
        self.path = path
        self.targets = targets

    def target(self, name=None):
        """The named target, or the only one when ``name`` is None."""
        if name is None:
            if len(self.targets) == 1:
                return next(iter(self.targets.values()))
            raise ConfigError(f"several targets in {self.path}; choose one of: {', '.join(sorted(self.targets))}")
        try:
            return self.targets[name]
        except KeyError:
            raise ConfigError(f"no target named {name!r} in {self.path}") from None

    def names(self):
        return sorted(self.targets)


def find_config(start=None, environ=None):
    """$DEPLOYKIT_CONFIG, else deploykit.json in ``start`` or one of its parents."""
    environ = os.environ if environ is None else environ
    if environ.get(ENV_VAR):
        return environ[ENV_VAR]
    here = os.path.abspath(start or os.getcwd())
    while True:
        candidate = os.path.join(here, DEFAULT_NAME)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(here)
        if parent == here:
            raise ConfigError(f"no {DEFAULT_NAME} found (set {ENV_VAR} or pass --config)")
        here = parent


def _merge(defaults, section):
    merged = dict(defaults)
    for key, value in section.items():
        if key == "env" and isinstance(value, dict) and isinstance(merged.get("env"), dict):
            env = dict(merged["env"])
            env.update(value)
            merged["env"] = env
        else:
            merged[key] = value
    return merged


def parse(data, path="<config>"):
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be an object")
    defaults = data.get("defaults", {})
    if not isinstance(defaults, dict):
        raise ConfigError(f"{path}: 'defaults' must be an object")
    unknown = set(defaults) - KNOWN_DEFAULTS
    if unknown:
        raise ConfigError(f"{path}: unknown key(s) in defaults: {', '.join(sorted(unknown))}")
    sections = data.get("targets")
    if not isinstance(sections, dict) or not sections:
        raise ConfigError(f"{path}: 'targets' must be a non-empty object")
    base_dir = os.path.dirname(os.path.abspath(path)) if path != "<config>" else os.getcwd()

    def resolve(value):
        return os.path.normpath(os.path.join(base_dir, os.path.expanduser(value)))

    targets = {}
    for name, section in sorted(sections.items()):
        if not isinstance(section, dict):
            raise ConfigError(f"{path}: target {name!r} must be an object")
        targets[name] = target_from_dict(name, _merge(defaults, section), resolve)
    return Config(path, targets)


def load(path=None):
    path = path or find_config()
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise ConfigError(f"configuration file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path}: invalid JSON: {exc}") from None
    return parse(data, path)
