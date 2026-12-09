"""The plugin hook registry.

Plugins register callables for named events; the deploy fires them in this order::

    pre_build -> post_build -> pre_activate -> post_activate
    post_rollback (when a failed health check rolled the target back, or on 'deploykit rollback')

The events used to be called before_build, after_build, before_activate, after_activate and
after_rollback; register() still accepts those names for existing plugins.

Every callback receives keyword arguments only: ``target`` (the Target), ``layout``,
``release`` (the release id) and ``options`` (the DeployOptions), plus event specific ones
(``artifact`` for post_build, ``previous`` for post_activate and post_rollback).

A callback of a "pre_" event may veto the step by raising any exception: the deploy stops
with HookError. Exceptions of the other events are recorded in ``registry.errors`` and the
deploy goes on; a notification plugin that is down must not fail a deploy that already
happened.
"""

from .errors import HookError

EVENTS = ("pre_build", "post_build", "pre_activate", "post_activate", "post_rollback")
LEGACY_EVENTS = {
    "before_build": "pre_build",
    "after_build": "post_build",
    "before_activate": "pre_activate",
    "after_activate": "post_activate",
    "after_rollback": "post_rollback",
}
VETO_EVENTS = frozenset({"pre_build", "pre_activate"})


def canonical(event):
    """The current name of ``event`` (legacy names are translated)."""
    return LEGACY_EVENTS.get(event, event)


class HookRegistry:
    def __init__(self):
        self._callbacks = {event: [] for event in EVENTS}
        self.errors = []

    def register(self, event, callback, name=None):
        event = canonical(event)
        if event not in self._callbacks:
            raise ValueError(f"unknown hook event {event!r}; known: {', '.join(EVENTS)}")
        if not callable(callback):
            raise TypeError("hook callback must be callable")
        self._callbacks[event].append((name or getattr(callback, "__qualname__", repr(callback)), callback))

    def callbacks(self, event):
        return [name for name, _ in self._callbacks.get(canonical(event), [])]

    def fire(self, event, **payload):
        """Call every callback of ``event``; see the module docstring for errors."""
        if event not in self._callbacks:
            raise ValueError(f"unknown hook event {event!r}")
        for name, callback in self._callbacks[event]:
            try:
                callback(**payload)
            except Exception as exc:
                if event in VETO_EVENTS:
                    raise HookError(f"{event} hook {name} stopped the deploy: {exc}") from exc
                self.errors.append((event, name, exc))

    def __len__(self):
        return sum(len(v) for v in self._callbacks.values())
