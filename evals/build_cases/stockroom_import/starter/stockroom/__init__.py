"""stockroom: a small inventory service (library + CLI).

See docs/ARCHITECTURE.md for the data model and the rules every write path
follows.
"""

from .clock import FixedClock, SystemClock
from .errors import (
    CorruptStore,
    DuplicateError,
    InsufficientStock,
    NotFoundError,
    StockroomError,
    StoreBusy,
    ValidationError,
)
from .models import Item, Location, Movement
from .sku import normalize_sku
from .storage import Store

__version__ = "1.7.0"

__all__ = [
    "CorruptStore",
    "DuplicateError",
    "FixedClock",
    "InsufficientStock",
    "Item",
    "Location",
    "Movement",
    "NotFoundError",
    "StockroomError",
    "Store",
    "StoreBusy",
    "SystemClock",
    "ValidationError",
    "normalize_sku",
]
