"""Loading plugins named in a target's "plugins" list.

A plugin is an importable module with a ``register(registry)`` function that registers its
callbacks on the given hooks.HookRegistry. Built-in plugins live in deploykit.contrib.
"""

import importlib

from .errors import ConfigError
from .hooks import HookRegistry


def load_plugin(name, registry):
    try:
        module = importlib.import_module(name)
    except ImportError as exc:
        raise ConfigError(f"cannot import plugin {name!r}: {exc}") from None
    setup = getattr(module, "register", None)
    if not callable(setup):
        raise ConfigError(f"plugin {name!r} has no register(registry) function")
    setup(registry)
    return module


def registry_for(target, registry=None):
    """A HookRegistry with every plugin of ``target`` registered."""
    registry = registry if registry is not None else HookRegistry()
    for name in target.plugins:
        load_plugin(name, registry)
    return registry
