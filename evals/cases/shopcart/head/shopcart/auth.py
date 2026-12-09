"""Who may do what.

A :class:`Session` is what the web layer gives the API after login. The rules:

* a customer may read and change only their own carts and orders;
* staff may act on any account; an API call that acts for another account takes an
  ``on_behalf_of`` argument, which only staff may set (:func:`acting_account`);
* an expired session may do nothing.

Every API function that takes a cart or order id must check it with :func:`require_owner`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from shopcart.errors import Forbidden


@dataclass(frozen=True)
class Session:
    account_id: str
    tier: str = "retail"
    is_staff: bool = False
    expires_at: datetime | None = None


def require_active(session: Session, now: datetime) -> None:
    if session.expires_at is not None and now >= session.expires_at:
        raise Forbidden("session expired")


def require_owner(session: Session, owner_id: str) -> None:
    if session.is_staff or owner_id == session.account_id:
        return
    raise Forbidden(f"{session.account_id} may not act on data of {owner_id}")


def require_staff(session: Session) -> None:
    if not session.is_staff:
        raise Forbidden(f"{session.account_id} is not staff")


def acting_account(session: Session, on_behalf_of: str | None = None) -> str:
    """The account an API call acts for: the session's own, or ``on_behalf_of`` for staff."""
    if on_behalf_of is None or on_behalf_of == session.account_id:
        return session.account_id
    require_staff(session)
    return on_behalf_of
