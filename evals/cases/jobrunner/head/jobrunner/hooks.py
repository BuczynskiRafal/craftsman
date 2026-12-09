"""Hooks: callbacks that observe a run.

Events and their payload (keyword arguments of the handler, after the event name):

============  ==================================================================
run_start     run_id, jobs (list of names)
run_end       run_id, results (list of JobResult)
job_start     run_id, job (Job), attempt
job_success   run_id, job, result (JobResult)
job_failure   run_id, job, result
job_retry     run_id, job, attempt (the attempt that failed), delay (seconds), error (str)
job_skip      run_id, job, result (skipped or cancelled)
============  ==================================================================

A hook must not break a run. By default an exception in a handler is logged and recorded in
``HookManager.failures`` and the run goes on. With ``strict=True`` (``--strict-hooks``) the
exception is raised as :class:`HookError` instead, which aborts the run: the executor stops, the
runner saves the state and the CLI exits with code 2.

Handlers of one event run in registration order. ``run_start`` and ``run_end`` fire on the thread
that called ``Executor.run``; the job events fire on the worker thread that runs the job, so with
more than one worker a handler can be called from several threads at once and must protect its
own state. Registering and unregistering is safe at any time, also from inside a handler.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any, Callable

from jobrunner.errors import HookError

log = logging.getLogger("jobrunner.hooks")

EVENTS = ("run_start", "run_end", "job_start", "job_success", "job_failure", "job_retry", "job_skip")

Handler = Callable[..., Any]


@dataclass(frozen=True)
class HookFailure:
    event: str
    handler: str
    error: str


def handler_name(handler: Handler) -> str:
    return getattr(handler, "__qualname__", None) or type(handler).__name__


class HookManager:
    def __init__(self, strict: bool = False) -> None:
        self.strict = strict
        self._lock = threading.Lock()
        self._handlers: dict[str, list[Handler]] = {event: [] for event in EVENTS}
        self._failures: list[HookFailure] = []

    @property
    def failures(self) -> list[HookFailure]:
        """A copy of the failures recorded so far."""
        with self._lock:
            return list(self._failures)

    def register(self, event: str, handler: Handler) -> None:
        if event not in self._handlers:
            raise ValueError(f"unknown hook event {event!r} (known: {', '.join(EVENTS)})")
        with self._lock:
            self._handlers[event].append(handler)

    def register_all(self, handler: Handler) -> None:
        """Register ``handler`` for every event (it receives the event name first)."""
        for event in EVENTS:
            self.register(event, handler)

    def on(self, event: str) -> Callable[[Handler], Handler]:
        def decorate(handler: Handler) -> Handler:
            self.register(event, handler)
            return handler

        return decorate

    def unregister(self, event: str, handler: Handler) -> bool:
        with self._lock:
            try:
                self._handlers[event].remove(handler)
            except (KeyError, ValueError):
                return False
        return True

    def handlers(self, event: str) -> list[Handler]:
        with self._lock:
            return list(self._handlers.get(event, []))

    def has_handlers(self, event: str) -> bool:
        with self._lock:
            return bool(self._handlers.get(event))

    def fire(self, event: str, **payload: Any) -> None:
        """Call every handler of ``event`` with ``(event, **payload)``.

        The handlers registered when ``fire`` starts are the ones called; the lock is not held
        while they run.
        """
        if event not in self._handlers:
            raise ValueError(f"unknown hook event {event!r}")
        for handler in self.handlers(event):
            try:
                handler(event, **payload)
            except Exception as exc:
                name = handler_name(handler)
                if self.strict:
                    raise HookError(event, name, exc) from exc
                log.warning("hook %s failed on %s: %r", name, event, exc)
                with self._lock:
                    self._failures.append(HookFailure(event, name, repr(exc)))
