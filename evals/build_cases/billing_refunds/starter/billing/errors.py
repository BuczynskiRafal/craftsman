"""Exception hierarchy of the billing library.

Callers (the HTTP gateway, the CLI) map these to responses, so pick the most specific
class that fits:

* ``ValidationError``   bad input or an operation not allowed in the current state (HTTP 422)
* ``CurrencyMismatch``  amounts in two different currencies were combined (HTTP 422)
* ``NotFound``          unknown id (HTTP 404)
* ``IdempotencyConflict`` an idempotency key was reused with a different payload (HTTP 409)
* ``InvariantViolation`` the books would become inconsistent; this is a bug, never user input

Never let ``KeyError``/``TypeError`` escape a public method.
"""

from __future__ import annotations


class BillingError(Exception):
    """Base class for every error raised on purpose by the library."""


class ValidationError(BillingError):
    pass


class CurrencyMismatch(ValidationError):
    def __init__(self, expected: str, got: str) -> None:
        super().__init__(f"currency mismatch: expected {expected}, got {got}")
        self.expected = expected
        self.got = got


class NotFound(BillingError):
    def __init__(self, kind: str, ident: str) -> None:
        super().__init__(f"{kind} not found: {ident}")
        self.kind = kind
        self.ident = ident


class Conflict(BillingError):
    pass


class IdempotencyConflict(Conflict):
    def __init__(self, scope: str, key: str) -> None:
        super().__init__(f"idempotency key {key!r} already used with a different request ({scope})")
        self.scope = scope
        self.key = key


class InvariantViolation(BillingError):
    pass
