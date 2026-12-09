"""docshare - multi-tenant document service library.

See docs/ARCHITECTURE.md for the invariants every module relies on.
"""

from .audit import AuditLog
from .clock import FrozenClock, SystemClock
from .errors import Conflict, DocshareError, NotFound, PermissionDenied, ValidationError
from .models import CommentView, DocumentView, IssuedApiKey
from .permissions import authorize, key_principal, user_principal
from .roles import Permission, Role
from .service import DocService

__all__ = [
    "AuditLog",
    "CommentView",
    "Conflict",
    "DocService",
    "DocshareError",
    "DocumentView",
    "FrozenClock",
    "IssuedApiKey",
    "NotFound",
    "Permission",
    "PermissionDenied",
    "Role",
    "SystemClock",
    "ValidationError",
    "authorize",
    "key_principal",
    "user_principal",
]
