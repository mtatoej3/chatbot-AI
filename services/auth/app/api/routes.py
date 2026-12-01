"""/auth/login, /auth/refresh, /auth/me, /users, /api-keys e /internal/api-keys/verify."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from common.errors import ProblemError
from common.pagination import Page, PageParams, page_params
from common.security import Principal, get_principal, require_admin

from .. import api_keys as keys
from ..config import get_settings
from ..db import get_session
from ..jwt import TokenError, create_access_token, create_refresh_token, decode_token
from ..models import ApiKey, User
from ..passwords import DUMMY_HASH, hash_password, needs_rehash, verify_password
from .schemas import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyOut,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserOut,
    UserUpdate,
    VerifyKeyRequest,
)

router = APIRouter()
settings = get_settings()


def _tokens(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(settings, user.id, user.role, user.email),
        refresh_token=create_refresh_token(settings, user.id),
        expires_in=settings.access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )


# ------------------------------------------------------------------ autenticazione


@router.post("/auth/login", response_model=TokenResponse, tags=["autenticazione"], summary="Login")
async def login(body: LoginRequest, session: AsyncSession = Depends(get_session)) -> TokenResponse:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None:
        verify_password(body.password, DUMMY_HASH)
        raise ProblemError(401, "Email o password non corretti")
    if not verify_password(body.password, user.password_hash) or not user.is_active:
        raise ProblemError(401, "Email o password non corretti")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
        await session.commit()
    return _tokens(user)


@router.post(
    "/auth/refresh", response_model=TokenResponse, tags=["autenticazione"], summary="Rinnova l'access token"
)
async def refresh(body: RefreshRequest, session: AsyncSession = Depends(get_session)) -> TokenResponse:
    try:
        claims = decode_token(settings, body.refresh_token, "refresh")
    except TokenError as exc:
        raise ProblemError(401, str(exc)) from exc
    user = await session.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active:
        raise ProblemError(401, "Utente non attivo")
    return _tokens(user)


@router.get("/auth/me", response_model=UserOut, tags=["autenticazione"], summary="Utente corrente")
async def me(
    principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_session)
) -> User:
    user = await session.get(User, principal.user_id)
    if user is None:
        raise ProblemError(404, "Utente non trovato (le API key non hanno un profilo utente)")
    return user


# ------------------------------------------------------------------ utenti (admin)


@router.get("/users", response_model=Page[UserOut], tags=["utenti"], summary="Elenca gli utenti")
async def list_users(
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Page[UserOut]:
    require_admin(principal)
    total = await session.scalar(select(func.count()).select_from(User)) or 0
    rows = await session.scalars(
        select(User).order_by(User.created_at.desc()).offset(params.offset).limit(params.limit)
    )
    return Page.build([UserOut.model_validate(u) for u in rows], params, total)


@router.post("/users", response_model=UserOut, status_code=201, tags=["utenti"], summary="Crea un utente")
async def create_user(
    body: UserCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> User:
    require_admin(principal)
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), role=body.role)
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ProblemError(409, "Esiste già un utente con questa email") from exc
    await session.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut, tags=["utenti"], summary="Modifica un utente")
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> User:
    require_admin(principal)
    user = await session.get(User, user_id)
    if user is None:
        raise ProblemError(404, "Utente non trovato")
    if user.id == principal.user_id and (body.role == "user" or body.is_active is False):
        raise ProblemError(409, "Non puoi rimuovere il ruolo admin o disattivare te stesso")
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password:
        user.password_hash = hash_password(body.password)
    await session.commit()
    await session.refresh(user)
    return user


# ------------------------------------------------------------------ API key (admin)


@router.get("/api-keys", response_model=list[ApiKeyOut], tags=["api key"], summary="Elenca le API key")
async def list_keys(
    principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_session)
) -> list[ApiKey]:
    require_admin(principal)
    rows = await session.scalars(select(ApiKey).order_by(ApiKey.created_at.desc()))
    return list(rows)


@router.post(
    "/api-keys",
    response_model=ApiKeyCreated,
    status_code=201,
    tags=["api key"],
    summary="Crea una API key (la chiave è mostrata una sola volta)",
)
async def create_api_key(
    body: ApiKeyCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> ApiKeyCreated:
    require_admin(principal)
    key, plain = await keys.create_key(session, body.name, list(body.scopes), principal.user_id)
    return ApiKeyCreated(**ApiKeyOut.model_validate(key).model_dump(), key=plain)


@router.delete("/api-keys/{key_id}", status_code=204, tags=["api key"], summary="Revoca una API key")
async def revoke_api_key(
    key_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Response:
    require_admin(principal)
    if await keys.revoke_key(session, key_id) is None:
        raise ProblemError(404, "API key non trovata")
    return Response(status_code=204)


# ------------------------------------------------------------------ interno (solo gateway)


@router.post("/internal/api-keys/verify", tags=["interno"])
async def verify_api_key(body: VerifyKeyRequest, session: AsyncSession = Depends(get_session)) -> dict:
    key = await keys.verify_key(session, body.key)
    if key is None:
        raise ProblemError(401, "API key non valida o revocata")
    return {"id": str(key.id), "name": key.name, "scopes": key.scopes}
