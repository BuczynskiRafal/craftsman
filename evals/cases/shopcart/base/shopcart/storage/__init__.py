"""Persistence of accounts, carts and orders.

``MemoryStore`` for tests and the demo, ``JsonStore`` for a data directory. Both implement
:class:`shopcart.storage.base.Store`.
"""

from shopcart.storage.base import Store
from shopcart.storage.jsonfile import JsonStore
from shopcart.storage.memory import MemoryStore

__all__ = ["JsonStore", "MemoryStore", "Store"]
