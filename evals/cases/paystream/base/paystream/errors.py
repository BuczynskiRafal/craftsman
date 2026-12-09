"""Exception hierarchy. The CLI prints any PaystreamError and exits with status 2."""

from __future__ import annotations


class PaystreamError(Exception):
    """Base class of every error the service raises on purpose."""


class ValidationError(PaystreamError):
    """Input that does not satisfy a documented rule."""


class InvalidAmount(ValidationError):
    """A money amount that cannot be parsed or is out of range."""


class NotFound(PaystreamError):
    """A record that does not exist."""


class StateError(PaystreamError):
    """An operation that is not allowed in the record's current state."""


class CatalogError(PaystreamError):
    """A plan or coupon definition that cannot be loaded."""


class StoreError(PaystreamError):
    """The data file cannot be read or written."""


class LedgerError(PaystreamError):
    """A journal entry the ledger refuses."""


class UnbalancedEntry(LedgerError):
    """Debits and credits of an entry differ."""


class UnknownAccount(LedgerError):
    """An entry names an account outside the chart of accounts."""


class PeriodClosed(LedgerError):
    """An entry is dated before the ledger's lock date."""


class GatewayError(PaystreamError):
    """The card gateway failed or answered something unexpected."""


class PaymentDeclined(GatewayError):
    """The card gateway declined a charge."""
