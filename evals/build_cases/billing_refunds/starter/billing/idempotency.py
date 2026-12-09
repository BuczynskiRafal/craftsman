"""Idempotency keys for money-moving calls.

The payment gateway client retries a call whenever it does not get an answer in time (and it
may retry from several workers at once), always with the same idempotency key. Rules:

* Keys are chosen by the client and are only unique per customer, so they are stored under a
  scope ``"<operation>:<customer_id>"``.
* Same scope + key + same request (same :func:`fingerprint`) -> return the result of the first
  call, even if the state changed since (a retried full payment must not fail with "already
  paid").
* Same scope + key + different request -> ``IdempotencyConflict``. Never silently return the
  earlier result for a different request.
* Look the key up *before* validating the request against current state, under the store
  lock; remember it only after the call succeeded (a failed call can be retried).
* Records live in ``store.idempotency`` so they survive save/load.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from .errors import IdempotencyConflict
from .models import IdempotencyRecord


def fingerprint(**request: object) -> str:
    """Stable hash of the normalised request fields."""
    blob = json.dumps(request, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def scope_for(operation: str, customer_id: str) -> str:
    return f"{operation}:{customer_id}"


class IdempotencyLog:
    def __init__(self, store) -> None:
        self.store = store

    def lookup(self, scope: str, key: str, request_fingerprint: str) -> str | None:
        """Id of the earlier result for this key, ``None`` if the key is new."""
        record = self.store.idempotency.get((scope, key))
        if record is None:
            return None
        if record.fingerprint != request_fingerprint:
            raise IdempotencyConflict(scope, key)
        return record.result_id

    def remember(self, scope: str, key: str, request_fingerprint: str, result_id: str, at: datetime) -> None:
        self.store.idempotency[(scope, key)] = IdempotencyRecord(scope, key, request_fingerprint, result_id, at)
