"""Verifica di JWT (Authorization: Bearer) e API key (X-API-Key)."""

from __future__ import annotations

import time
import uuid

import jwt
from starlette.requests import Request

from common.errors import ProblemError
from common.http_client import InternalClient
from common.security import VALID_SCOPES, Principal, hash_api_key

from .config import Settings


class Authenticator:
    def __init__(self, settings: Settings, auth_client: InternalClient) -> None:
        self.settings = settings
        self.auth_client = auth_client
        self._key_cache: dict[str, tuple[float, Principal | None]] = {}

    def decode_access_token(self, token: str) -> Principal:
        try:
            claims = jwt.decode(
                token,
                self.settings.jwt_secret,
                algorithms=[self.settings.jwt_algorithm],
                options={"require": ["exp", "sub", "type"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise ProblemError(401, "Token scaduto") from exc
        except jwt.PyJWTError as exc:
            raise ProblemError(401, "Token non valido") from exc
        if claims.get("type") != "access":
            raise ProblemError(401, "È richiesto un access token")
        try:
            user_id = uuid.UUID(str(claims["sub"]))
        except ValueError as exc:
            raise ProblemError(401, "Token non valido") from exc
        return Principal(
            user_id=user_id,
            role=str(claims.get("role", "user")),
            auth_type="jwt",
            scopes=frozenset(VALID_SCOPES),
        )

    async def verify_api_key(self, key: str) -> Principal:
        cache_key = hash_api_key(key)
        now = time.monotonic()
        cached = self._key_cache.get(cache_key)
        if cached and cached[0] > now:
            principal = cached[1]
        else:
            resp = await self.auth_client.request(
                "POST", "/internal/api-keys/verify", json={"key": key}
            )
            if resp.status_code == 200:
                data = resp.json()
                principal = Principal(
                    user_id=uuid.UUID(data["id"]),
                    role="apikey",
                    auth_type="apikey",
                    scopes=frozenset(data.get("scopes", [])),
                )
            elif resp.status_code in (401, 404):
                principal = None
            else:
                raise ProblemError(502, "Verifica API key non disponibile")
            self._key_cache[cache_key] = (now + self.settings.api_key_cache_seconds, principal)
        if principal is None:
            raise ProblemError(401, "API key non valida o revocata")
        return principal

    async def authenticate(self, request: Request) -> Principal:
        authz = request.headers.get("authorization", "")
        api_key = request.headers.get("x-api-key")
        if authz.lower().startswith("bearer "):
            return self.decode_access_token(authz[7:].strip())
        if api_key:
            return await self.verify_api_key(api_key.strip())
        raise ProblemError(
            401,
            "Autenticazione richiesta: header Authorization: Bearer <JWT> oppure X-API-Key",
        )


def required_scope(method: str) -> str:
    return "read" if method.upper() in ("GET", "HEAD", "OPTIONS") else "write"
