"""Customer and staff accounts.

Accounts are identified by ``account_id`` (lower case, see
:func:`shopcart.validation.require_account_id`). Releases before 1.7 called the field
``user_id``; ``from_dict`` still reads that name.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from shopcart.errors import NotFound, ValidationError
from shopcart.validation import require_account_id, require_region

TIERS = ("retail", "wholesale")


@dataclass
class Account:
    account_id: str
    email: str
    name: str
    tier: str = "retail"
    region: str = "US-CA"
    is_staff: bool = False
    wishlist: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.account_id = require_account_id(self.account_id)
        self.region = require_region(self.region)
        if self.tier not in TIERS:
            raise ValidationError(f"unknown tier: {self.tier}")
        if "@" not in self.email:
            raise ValidationError(f"bad email: {self.email!r}")

    def to_dict(self) -> dict:
        return {
            "account_id": self.account_id,
            "email": self.email,
            "name": self.name,
            "tier": self.tier,
            "region": self.region,
            "is_staff": self.is_staff,
            "wishlist": list(self.wishlist),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Account:
        return cls(
            account_id=data["account_id"] if "account_id" in data else data["user_id"],
            email=data["email"],
            name=data.get("name", ""),
            tier=data.get("tier", "retail"),
            region=data.get("region", "US-CA"),
            is_staff=bool(data.get("is_staff", False)),
            wishlist=list(data.get("wishlist", [])),
        )


class AccountDirectory:
    """Accounts by id, backed by the store."""

    def __init__(self, store) -> None:
        self.store = store

    def add(self, account: Account) -> Account:
        if self.store.has_account(account.account_id):
            raise ValidationError(f"account exists: {account.account_id}")
        if self.find_by_email(account.email) is not None:
            raise ValidationError(f"email in use: {account.email}")
        self.store.save_account(account)
        return account

    def get(self, account_id: str) -> Account:
        return self.store.load_account(require_account_id(account_id))

    def find_by_email(self, email: str) -> Account | None:
        wanted = email.strip().lower()
        for account in self.store.list_accounts():
            if account.email.lower() == wanted:
                return account
        return None

    def update(self, account: Account) -> Account:
        if not self.store.has_account(account.account_id):
            raise NotFound(f"no account {account.account_id}")
        self.store.save_account(account)
        return account
