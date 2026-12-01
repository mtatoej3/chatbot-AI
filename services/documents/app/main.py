"""document-service: upload, file, tag, metadati, stato di indicizzazione, ricerca (schema documents)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from sqlalchemy import select

from common.app import create_app

from .api.routes import router
from .deps import ai_client, db, index_queue, settings, storage
from .models import STATUS_UPLOADED, Document

log = logging.getLogger("documents")


async def requeue_loop() -> None:
    """Ripubblica i documenti rimasti nello stato "caricato" (es. RabbitMQ non disponibile)."""
    while True:
        await asyncio.sleep(60)
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.requeue_after_seconds)
            async with db.sessionmaker() as session:
                ids = list(
                    await session.scalars(
                        select(Document.id)
                        .where(Document.status == STATUS_UPLOADED, Document.created_at < cutoff)
                        .limit(100)
                    )
                )
            for doc_id in ids:
                await index_queue.publish(doc_id)
            if ids:
                log.info("ripubblicati %d documenti in attesa di indicizzazione", len(ids))
        except Exception:  # noqa: BLE001
            log.exception("controllo dei documenti in attesa non riuscito")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(requeue_loop())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    await index_queue.close()
    await ai_client.aclose()
    await db.dispose()


async def _storage_check() -> None:
    storage.writable()


app = create_app(
    "document-service",
    "document-service",
    ready_checks={"database": db.ping, "rabbitmq": index_queue.ping, "storage": _storage_check},
    lifespan=lifespan,
)
app.include_router(router)
