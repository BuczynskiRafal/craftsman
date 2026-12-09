"""The plugin hook registry.

Plugins register callables for named events; the deploy fires them in this order::

    before_build -> after_build -> before_activate -> after_activate
    after_rollback (when a failed health check rolled the target back, or on 'deploykit rollback')

Every callback receives keyword arguments only: ``target`` (the Target), ``layout`` and
``release`` (the release id), plus event specific ones (``artifact`` for after_build,
``previous`` for after_activate and after_rollback).

A callback of a "before_" event may veto the step by raising any exception: the deploy stops
with HookError. Exceptions of the other events are recorded in ``registry.errors`` and the
deploy goes on; a notification plugin that is down must not fail a deploy that already
happened.
"""

from .errors import HookError

EVENTS = ("before_build", "after_build", "before_activate", "after_activate", "after_rollback")
VETO_EVENTS = frozenset({"before_build", "before_activate"})


class HookRegistry:
    def __init__(self):
        self._callbacks = {event: [] for event in EVENTS}
        self.errors = []

    def register(self, event, callback, name=None):
        if event not in self._callbacks:
            raise ValueError(f"unknown hook event {event!r}; known: {', '.join(EVENTS)}")
        if not callable(callback):
            raise TypeError("hook callback must be callable")
        self._callbacks[event].append((name or getattr(callback, "__qualname__", repr(callback)), callback))

    def callbacks(self, event):
        return [name for name, _ in self._callbacks.get(event, [])]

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
