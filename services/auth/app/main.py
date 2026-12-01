"""auth-service: utenti, login, JWT, API key e ruoli (schema auth)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from common.app import create_app

from .api.routes import router
from .config import get_settings
from .db import db
from .models import User
from .passwords import MIN_PASSWORD_LENGTH, hash_password

log = logging.getLogger("auth")


async def bootstrap_admin() -> None:
    """Crea l'amministratore iniziale da ADMIN_EMAIL/ADMIN_PASSWORD se non ne esiste uno."""
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password:
        return
    if len(settings.admin_password) < MIN_PASSWORD_LENGTH:
        log.warning("ADMIN_PASSWORD troppo corta (minimo %s caratteri): admin non creato", MIN_PASSWORD_LENGTH)
        return
    async with db.sessionmaker() as session:
        existing = await session.scalar(select(User).where(User.role == "admin").limit(1))
        if existing is not None:
            return
        session.add(
            User(
                email=settings.admin_email.lower(),
                password_hash=hash_password(settings.admin_password),
                role="admin",
            )
        )
        await session.commit()
        log.info("amministratore iniziale creato: %s", settings.admin_email)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        await bootstrap_admin()
    except SQLAlchemyError:
        log.exception("bootstrap dell'amministratore non riuscito")
    yield
    await db.dispose()


app = create_app(
    "auth-service",
    "auth-service",
    ready_checks={"database": db.ping},
    lifespan=lifespan,
)
app.include_router(router)
