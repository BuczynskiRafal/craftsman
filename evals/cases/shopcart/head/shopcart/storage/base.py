"""The store contract.

* ``load_*`` raise :class:`~shopcart.errors.NotFound` for an unknown id.
* Every object returned is a fresh copy: changing it changes nothing in the store until it is
  saved again. Callers may therefore mutate what they load.
* ``list_*`` return objects sorted by id. ``list_carts`` and ``list_orders`` filter by the
  owning account when ``account_id`` is given.
* Records written before 1.7 (``user_id`` instead of ``account_id``) load and filter like new
  ones.
* ``next_id`` never returns the same id twice for a kind, also across processes.
"""

from __future__ import annotations

from shopcart.accounts import Account
from shopcart.cart import Cart
from shopcart.order import Order


class Store:
    def save_account(self, account: Account) -> None:
        raise NotImplementedError

    def load_account(self, account_id: str) -> Account:
        raise NotImplementedError

    def has_account(self, account_id: str) -> bool:
        raise NotImplementedError

    def list_accounts(self) -> list[Account]:
        raise NotImplementedError

    def save_cart(self, cart: Cart) -> None:
        raise NotImplementedError

    def load_cart(self, cart_id: str) -> Cart:
        raise NotImplementedError

    def list_carts(self, account_id: str | None = None, status: str | None = None) -> list[Cart]:
        raise NotImplementedError

    def save_order(self, order: Order) -> None:
        raise NotImplementedError

    def load_order(self, order_id: str) -> Order:
        raise NotImplementedError

    def list_orders(self, account_id: str | None = None) -> list[Order]:
        raise NotImplementedError

    def next_id(self, kind: str) -> str:
        raise NotImplementedError
