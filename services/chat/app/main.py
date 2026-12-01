"""chat-service: chat, messaggi, tag e categorie, orchestrazione RAG, streaming SSE (schema chat)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from common.app import create_app

from .api.routes import router
from .deps import ai_client, db, documents_client


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await ai_client.aclose()
    await documents_client.aclose()
    await db.dispose()


app = create_app("chat-service", "chat-service", ready_checks={"database": db.ping}, lifespan=lifespan)
app.include_router(router)
