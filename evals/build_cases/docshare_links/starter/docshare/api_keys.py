"""Workspace API keys: bearer credentials for automation.

A key is issued by a member, carries a ``scope`` role and acts as principal
``key:<key_id>``. Its effective role is re-derived from the issuer on every check
(``permissions._resolve_key``), so it never outranks or outlives the issuer.

* The secret is returned once; only ``hash_secret(secret)`` is stored.
* ``authenticate_api_key`` answers ``NotFound`` for unknown, revoked and expired
  secrets alike - callers must not be able to tell them apart.
* Revocation invalidates the cached resolutions of the key's principal in the
  same locked section, so it is effective on the very next call.
* Audit entries reference keys by id and fingerprint, never by secret.
"""

from __future__ import annotations

from datetime import datetime

from .clock import is_expired, require_aware
from .errors import NotFound, PermissionDenied, ValidationError
from .ids import fingerprint, hash_secret, new_secret, secret_matches
from .models import ApiKey, IssuedApiKey
from .permissions import authorize, key_principal, split_principal
from .roles import Permission, at_most, parse_role


class ApiKeyOps:
    def create_api_key(
        self,
        principal: str,
        workspace_id: str,
        *,
        scope: object = "viewer",
        expires_at: datetime | None = None,
        label: str = "",
    ) -> IssuedApiKey:
        key_scope = parse_role(scope, field="scope")
        deadline = require_aware(expires_at, "expires_at") if expires_at is not None else None
        with self.store.lock:
            kind, _ = split_principal(principal)
            if kind != "user":
                raise PermissionDenied(principal, "create_api_key", workspace_id)
            actor_role = authorize(self, principal, Permission.READ, workspace_id=workspace_id)
            if not at_most(key_scope, actor_role):
                raise PermissionDenied(principal, "scope_" + key_scope.value, workspace_id)
            now = self.clock.now()
            if deadline is not None and is_expired(deadline, now):
                raise ValidationError("expires_at must be in the future")
            secret = new_secret()
            key = ApiKey(self.ids.next("key"), workspace_id, principal, key_scope, hash_secret(secret), now, deadline, None, label)
            self.store.api_keys[key.key_id] = key
            self._audit(
                workspace_id,
                principal,
                "key.created",
                f"key:{key.key_id}",
                scope=key_scope.value,
                fingerprint=fingerprint(secret),
            )
            return IssuedApiKey(key.key_id, workspace_id, key_scope, secret, deadline, key_principal(key.key_id))

    def authenticate_api_key(self, secret: str) -> str:
        """Return the ``key:<id>`` principal for a live secret."""
        if not isinstance(secret, str) or not secret:
            raise NotFound("api key")
        with self.store.lock:
            now = self.clock.now()
            for key in self.store.api_keys.values():
                if secret_matches(secret, key.secret_hash):
                    if key.revoked_at is not None or is_expired(key.expires_at, now):
                        break
                    return key_principal(key.key_id)
            raise NotFound("api key")

    def revoke_api_key(self, principal: str, workspace_id: str, key_id: str) -> None:
        with self.store.lock:
            key = self.store.api_keys.get(key_id)
            if key is None or key.workspace_id != workspace_id:
                raise NotFound("api key", key_id)
            if principal != key.owner:
                authorize(self, principal, Permission.MANAGE_MEMBERS, workspace_id=workspace_id)
            else:
                authorize(self, principal, Permission.READ, workspace_id=workspace_id)
            if key.revoked_at is None:
                key.revoked_at = self.clock.now()
            self.cache.invalidate(principal=key_principal(key_id))
            self._audit(workspace_id, principal, "key.revoked", f"key:{key_id}")

    def list_api_keys(self, principal: str, workspace_id: str) -> list[ApiKey]:
        with self.store.lock:
            authorize(self, principal, Permission.MANAGE_MEMBERS, workspace_id=workspace_id)
            return sorted(
                (k for k in self.store.api_keys.values() if k.workspace_id == workspace_id), key=lambda k: k.key_id
            )
