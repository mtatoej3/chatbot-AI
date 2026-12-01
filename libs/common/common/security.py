"""Identità propagata dal gateway, hash delle API key e verifica degli scope.

Il gateway autentica la richiesta (JWT o X-API-Key) e inoltra ai servizi interni
gli header X-User-Id, X-User-Role, X-Auth-Type e X-Scopes. I servizi interni non
sono raggiungibili dall'esterno della rete Docker (RNF-05), quindi si fidano di
questi header; il gateway rimuove sempre quelli inviati dal client.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass, field

from fastapi import Header

from .errors import ProblemError

API_KEY_PREFIX = "pak_"
SCOPE_READ = "read"
SCOPE_WRITE = "write"
VALID_SCOPES = frozenset({SCOPE_READ, SCOPE_WRITE})

IDENTITY_HEADERS = ("x-user-id", "x-user-role", "x-auth-type", "x-scopes", "x-user-email")


def generate_api_key() -> str:
    return API_KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    """SHA-256 della chiave: la chiave ha 256 bit di entropia, quindi un hash
    veloce è sufficiente e permette la ricerca diretta per hash."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def verify_api_key(key: str, key_hash: str) -> bool:
    return hmac.compare_digest(hash_api_key(key), key_hash)


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    role: str
    auth_type: str = "jwt"
    scopes: frozenset[str] = field(default_factory=lambda: frozenset(VALID_SCOPES))

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def can_access(self, owner_id: uuid.UUID) -> bool:
        return self.is_admin or owner_id == self.user_id

    def require_scope(self, scope: str) -> None:
        if scope not in self.scopes:
            raise ProblemError(403, f"La chiave non ha lo scope '{scope}'")


def get_principal(
    x_user_id: str | None = Header(default=None, include_in_schema=False),
    x_user_role: str | None = Header(default=None, include_in_schema=False),
    x_auth_type: str | None = Header(default=None, include_in_schema=False),
    x_scopes: str | None = Header(default=None, include_in_schema=False),
) -> Principal:
    if not x_user_id:
        raise ProblemError(401, "Autenticazione richiesta")
    try:
        uid = uuid.UUID(x_user_id)
    except ValueError as exc:
        raise ProblemError(401, "Identità non valida") from exc
    scopes = (
        frozenset(s for s in x_scopes.split(",") if s) if x_scopes else frozenset(VALID_SCOPES)
    )
    return Principal(
        user_id=uid,
        role=x_user_role or "user",
        auth_type=x_auth_type or "jwt",
        scopes=scopes,
    )


def require_admin(principal: Principal) -> Principal:
    if not principal.is_admin:
        raise ProblemError(403, "Operazione riservata agli amministratori")
    return principal


def identity_headers(principal: Principal) -> dict[str, str]:
    return {
        "X-User-Id": str(principal.user_id),
        "X-User-Role": principal.role,
        "X-Auth-Type": principal.auth_type,
        "X-Scopes": ",".join(sorted(principal.scopes)),
    }
