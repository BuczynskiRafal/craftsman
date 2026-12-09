"""A store that keeps everything in dictionaries (as the JSON store would write it)."""

from __future__ import annotations

import copy
import threading

from shopcart.accounts import Account
from shopcart.cart import Cart
from shopcart.errors import NotFound
from shopcart.ids import format_id
from shopcart.order import Order
from shopcart.storage.base import Store


class MemoryStore(Store):
    def __init__(self) -> None:
        self._accounts: dict[str, dict] = {}
        self._carts: dict[str, dict] = {}
        self._orders: dict[str, dict] = {}
        self._counters: dict[str, int] = {}
        self._lock = threading.Lock()

    # accounts

    def save_account(self, account: Account) -> None:
        self._accounts[account.account_id] = account.to_dict()

    def load_account(self, account_id: str) -> Account:
        try:
            return Account.from_dict(copy.deepcopy(self._accounts[account_id]))
        except KeyError:
            raise NotFound(f"no account {account_id}") from None

    def has_account(self, account_id: str) -> bool:
        return account_id in self._accounts

    def list_accounts(self) -> list[Account]:
        return [Account.from_dict(copy.deepcopy(self._accounts[k])) for k in sorted(self._accounts)]

    # carts

    def save_cart(self, cart: Cart) -> None:
        self._carts[cart.cart_id] = cart.to_dict()

    def load_cart(self, cart_id: str) -> Cart:
        try:
            return Cart.from_dict(copy.deepcopy(self._carts[cart_id]))
        except KeyError:
            raise NotFound(f"no cart {cart_id}") from None

    def list_carts(self, account_id: str | None = None, status: str | None = None) -> list[Cart]:
        carts = [Cart.from_dict(copy.deepcopy(self._carts[k])) for k in sorted(self._carts)]
        return [
            c
            for c in carts
            if (account_id is None or c.account_id == account_id) and (status is None or c.status == status)
        ]

    # orders

    def save_order(self, order: Order) -> None:
        self._orders[order.order_id] = order.to_dict()

    def load_order(self, order_id: str) -> Order:
        try:
            return Order.from_dict(copy.deepcopy(self._orders[order_id]))
        except KeyError:
            raise NotFound(f"no order {order_id}") from None

    def list_orders(self, account_id: str | None = None) -> list[Order]:
        orders = [Order.from_dict(copy.deepcopy(self._orders[k])) for k in sorted(self._orders)]
        return [o for o in orders if account_id is None or o.account_id == account_id]

    def next_id(self, kind: str) -> str:
        with self._lock:
            self._counters[kind] = self._counters.get(kind, 0) + 1
            return format_id(kind, self._counters[kind])

    # used by tests that load data written by older versions

    def import_raw(self, collection: str, rows: list[dict]) -> None:
        target = {"accounts": self._accounts, "carts": self._carts, "orders": self._orders}[collection]
        for row in rows:
            if collection == "accounts":
                key = row["account_id"] if "account_id" in row else row["user_id"]
            else:
                key = row["cart_id" if collection == "carts" else "order_id"]
            target[key] = copy.deepcopy(row)
