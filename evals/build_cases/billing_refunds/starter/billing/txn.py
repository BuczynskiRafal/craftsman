"""The ``@mutating`` decorator.

Every public ``BillingService`` method that changes state is decorated with
``@mutating(subject=...)``. The wrapper

* holds ``store.lock`` for the whole call, so check-then-act sequences (is there enough left
  to pay? has this key been used?) cannot interleave between threads;
* writes exactly one audit entry when the call succeeds (``action`` = method name,
  ``subject`` = the named argument, or ``result.<attr>``), and none when it raises.

Do not take the lock or write audit entries by hand in service methods.
"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])


def mutating(subject: str) -> Callable[[F], F]:
    def decorate(fn: F) -> F:
        signature = inspect.signature(fn)

        @functools.wraps(fn)
        def wrapper(self, *args: Any, **kwargs: Any) -> Any:
            with self.store.lock:
                result = fn(self, *args, **kwargs)
                if subject.startswith("result."):
                    subject_id = getattr(result, subject[len("result."):])
                else:
                    bound = signature.bind(self, *args, **kwargs)
                    subject_id = bound.arguments.get(subject)
                self.audit.record(action=fn.__name__, subject=str(subject_id), at=self.clock.now())
                return result

        wrapper.__mutating__ = True  # type: ignore[attr-defined]
        return wrapper  # type: ignore[return-value]

    return decorate
