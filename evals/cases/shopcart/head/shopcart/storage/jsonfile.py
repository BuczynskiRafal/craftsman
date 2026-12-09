"""A store in a data directory: ``accounts.json``, ``carts.json``, ``orders.json``, ``ids.json``.

Every collection is one JSON object keyed by id. Writes go to a temporary file in the same
directory that replaces the old file (``os.replace``), so a crash never leaves half a file. A
lock file serialises writers of different processes; within a process ``self._lock`` does.

Records written before 1.7 are upgraded when they are read (:func:`_upgrade`); the file is
rewritten in the new format the next time the record is saved.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Iterator

from shopcart.accounts import Account
from shopcart.cart import Cart
from shopcart.errors import NotFound
from shopcart.ids import format_id
from shopcart.order import Order
from shopcart.storage.base import Store

COLLECTIONS = ("accounts", "carts", "orders", "ids")


def _upgrade(row: dict) -> dict:
    """Rename the owner field of a record written before 1.7 (``user_id``)."""
    if "user_id" in row:
        row["account_id"] = row.pop("user_id")
    return row


class JsonStore(Store):
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    # files

    def _path(self, collection: str) -> Path:
        if collection not in COLLECTIONS:
            raise ValueError(collection)
        return self.root / f"{collection}.json"

    def _read(self, collection: str) -> dict:
        path = self._path(collection)
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def _write(self, collection: str, data: dict) -> None:
        path = self._path(collection)
        fd, tmp = tempfile.mkstemp(prefix=f".{collection}.", suffix=".tmp", dir=self.root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, sort_keys=True)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            raise

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        lock_path = self.root / ".lock"
        with self._lock:
            fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
            try:
                try:
                    import fcntl
                except ImportError:  # Windows: in-process lock only
                    fcntl = None
                if fcntl is not None:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                os.close(fd)

    def _update(self, collection: str, key: str, row: dict) -> None:
        with self._locked():
            data = self._read(collection)
            data[key] = row
            self._write(collection, data)

    def _get(self, collection: str, key: str, what: str) -> dict:
        try:
            return _upgrade(self._read(collection)[key])
        except KeyError:
            raise NotFound(f"no {what} {key}") from None

    def _rows(self, collection: str) -> list[dict]:
        data = self._read(collection)
        return [_upgrade(data[k]) for k in sorted(data)]

    # accounts

    def save_account(self, account: Account) -> None:
        self._update("accounts", account.account_id, account.to_dict())

    def load_account(self, account_id: str) -> Account:
        return Account.from_dict(self._get("accounts", account_id, "account"))

    def has_account(self, account_id: str) -> bool:
        return account_id in self._read("accounts")

    def list_accounts(self) -> list[Account]:
        return [Account.from_dict(row) for row in self._rows("accounts")]

    # carts

    def save_cart(self, cart: Cart) -> None:
        self._update("carts", cart.cart_id, cart.to_dict())

    def load_cart(self, cart_id: str) -> Cart:
        return Cart.from_dict(self._get("carts", cart_id, "cart"))

    def list_carts(self, account_id: str | None = None, status: str | None = None) -> list[Cart]:
        return [
            Cart.from_dict(row)
            for row in self._rows("carts")
            if (account_id is None or row["account_id"] == account_id)
            and (status is None or row.get("status", "open") == status)
        ]

    # orders

    def save_order(self, order: Order) -> None:
        self._update("orders", order.order_id, order.to_dict())

    def load_order(self, order_id: str) -> Order:
        return Order.from_dict(self._get("orders", order_id, "order"))

    def list_orders(self, account_id: str | None = None) -> list[Order]:
        return [
            Order.from_dict(row)
            for row in self._rows("orders")
            if account_id is None or row["account_id"] == account_id
        ]

    def next_id(self, kind: str) -> str:
        with self._locked():
            counters = self._read("ids")
            counters[kind] = int(counters.get(kind, 0)) + 1
            self._write("ids", counters)
            return format_id(kind, counters[kind])
