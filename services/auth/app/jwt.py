"""Emissione e verifica di access token e refresh token JWT (RF-01)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt as pyjwt

from .config import Settings


class TokenError(Exception):
    pass


def _encode(settings: Settings, claims: dict[str, Any]) -> str:
    return pyjwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(settings: Settings, user_id: uuid.UUID, role: str, email: str) -> str:
    now = datetime.now(timezone.utc)
    return _encode(
        settings,
        {
            "sub": str(user_id),
            "role": role,
            "email": email,
            "type": "access",
            "iat": now,
            "exp": now + timedelta(minutes=settings.access_token_minutes),
            "jti": uuid.uuid4().hex,
        },
    )


def create_refresh_token(settings: Settings, user_id: uuid.UUID) -> str:
    now = datetime.now(timezone.utc)
    return _encode(
        settings,
        {
            "sub": str(user_id),
            "type": "refresh",
            "iat": now,
            "exp": now + timedelta(days=settings.refresh_token_days),
            "jti": uuid.uuid4().hex,
        },
    )


def decode_token(settings: Settings, token: str, expected_type: str) -> dict[str, Any]:
    try:
        claims = pyjwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "type"]},
        )
    except pyjwt.ExpiredSignatureError as exc:
        raise TokenError("Token scaduto") from exc
    except pyjwt.PyJWTError as exc:
        raise TokenError("Token non valido") from exc
    if claims.get("type") != expected_type:
        raise TokenError(f"È richiesto un {expected_type} token")
    return claims
