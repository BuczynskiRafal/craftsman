"""Client of the card gateway.

The gateway speaks JSON over HTTPS. A charge request names the gateway's customer reference, the
amount as a decimal string with two places ("12.50") and the ISO currency code in lower case, plus
an idempotency key so that a retried request never charges twice. Refunds name the charge and the
amount in the same format.

``SandboxTransport`` answers in memory and is what the CLI uses unless the settings say
``"gateway": "http"``. It approves every charge except for customer references that start with
``decline``, and it keeps the requests it saw for inspection.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from paystream.errors import GatewayError, PaymentDeclined


class Transport(Protocol):
    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Charge:
    id: str
    amount: Decimal
    currency: str


def _amount_text(amount: float | Decimal) -> str:
    value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value <= 0:
        raise GatewayError(f"refusing to send a non-positive amount: {value}")
    return f"{value:.2f}"


class GatewayClient:
    def __init__(self, transport: Transport) -> None:
        self.transport = transport

    def charge(self, customer_ref: str, amount: float, currency: str, idempotency_key: str) -> Charge:
        payload = {
            "customer": customer_ref,
            "amount": _amount_text(amount),
            "currency": currency.lower(),
            "idempotency_key": idempotency_key,
        }
        answer = self.transport.post("/v1/charges", payload)
        status = answer.get("status")
        if status == "declined":
            raise PaymentDeclined(answer.get("decline_reason", "declined"))
        if status != "succeeded" or "id" not in answer:
            raise GatewayError(f"unexpected gateway answer: {answer!r}")
        return Charge(answer["id"], Decimal(answer["amount"]), answer.get("currency", currency.lower()))

    def refund(self, charge_id: str, amount: float) -> str:
        """Refund ``amount`` of the charge ``charge_id``; returns the gateway's refund id."""
        answer = self.transport.post("/v1/refunds", {"charge": charge_id, "amount": _amount_text(amount)})
        if answer.get("status") != "succeeded" or "id" not in answer:
            raise GatewayError(f"refund of {charge_id} failed: {answer!r}")
        return answer["id"]


class SandboxTransport:
    """In-memory gateway for development and tests."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self._charges: dict[str, Decimal] = {}
        self._refunded: dict[str, Decimal] = {}

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.requests.append((path, dict(payload)))
        if path == "/v1/charges":
            if str(payload["customer"]).startswith("decline"):
                return {"status": "declined", "decline_reason": "card_declined"}
            charge_id = f"ch_{len(self._charges) + 1:05d}"
            self._charges[charge_id] = Decimal(payload["amount"])
            return {"status": "succeeded", "id": charge_id, "amount": payload["amount"],
                    "currency": payload["currency"]}
        if path == "/v1/refunds":
            charge_id = payload["charge"]
            amount = Decimal(payload["amount"])
            if charge_id not in self._charges:
                return {"status": "failed", "error": "no such charge"}
            left = self._charges[charge_id] - self._refunded.get(charge_id, Decimal(0))
            if amount > left:
                return {"status": "failed", "error": "amount exceeds charge"}
            self._refunded[charge_id] = self._refunded.get(charge_id, Decimal(0)) + amount
            return {"status": "succeeded", "id": f"re_{len(self._refunded):05d}"}
        return {"status": "failed", "error": f"unknown path {path}"}


class HttpTransport:
    """The real gateway. Never used by the tests."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                     "Idempotency-Key": str(payload.get("idempotency_key", ""))},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                raise GatewayError(f"gateway HTTP {exc.code}: {body[:200]}") from None
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
            raise GatewayError(f"gateway unreachable: {exc}") from None
