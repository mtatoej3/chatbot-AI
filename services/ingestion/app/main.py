"""ingestion-worker: consuma la coda, estrae il testo, crea chunk ed embedding.

Stati: uploaded (caricato) -> processing (in elaborazione) -> indexed (indicizzato) | error (errore).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import os
import signal
import uuid
from datetime import datetime, timezone

import aio_pika
import httpx
from aio_pika.abc import AbstractIncomingMessage
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from common.http_client import InternalClient
from common.logging import request_id_var, setup_logging

from .chunking import chunk_pages
from .config import Settings, get_settings
from .embed import embed_texts
from .extract import extract
from .retry import PermanentError, RetryExhausted, describe, with_retry

log = logging.getLogger("ingestion")


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.7g}" for v in values) + "]"


class Worker:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine: AsyncEngine = create_async_engine(settings.database_url, pool_pre_ping=True, pool_size=5)
        self.ai = InternalClient(settings.ai_service_url, timeout=httpx.Timeout(180.0, connect=5.0))
        self.http = httpx.AsyncClient(timeout=10.0)
        self.connected = False

    # ------------------------------------------------------------------ database

    async def _load(self, doc_id: uuid.UUID) -> dict | None:
        async with self.engine.connect() as conn:
            row = (
                await conn.execute(
                    text(
                        "SELECT id, storage_path, extension, status, uploaded_by "
                        "FROM documents.documents WHERE id = :id"
                    ),
                    {"id": doc_id},
                )
            ).mappings().first()
        return dict(row) if row else None

    async def _set_status(self, doc_id: uuid.UUID, status: str, reason: str | None = None) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE documents.documents SET status = :s, error_reason = :r WHERE id = :id"),
                {"s": status, "r": reason[:2000] if reason else None, "id": doc_id},
            )

    async def _store_chunks(self, doc_id: uuid.UUID, chunks, vectors) -> None:  # type: ignore[no-untyped-def]
        async with self.engine.begin() as conn:
            await conn.execute(text("DELETE FROM documents.document_chunks WHERE document_id = :id"), {"id": doc_id})
            await conn.execute(
                text(
                    "INSERT INTO documents.document_chunks "
                    "(id, document_id, chunk_index, content, embedding, page, token_count) "
                    "VALUES (:id, :doc, :idx, :content, CAST(:emb AS vector), :page, :tokens)"
                ),
                [
                    {
                        "id": uuid.uuid4(),
                        "doc": doc_id,
                        "idx": c.index,
                        "content": c.content,
                        "emb": vector_literal(v),
                        "page": c.page,
                        "tokens": c.token_count,
                    }
                    for c, v in zip(chunks, vectors, strict=True)
                ],
            )
            await conn.execute(
                text(
                    "UPDATE documents.documents SET status = 'indexed', error_reason = NULL, "
                    "chunk_count = :n, indexed_at = :ts WHERE id = :id"
                ),
                {"n": len(chunks), "ts": datetime.now(timezone.utc), "id": doc_id},
            )

    # ------------------------------------------------------------------ pipeline

    async def process(self, doc_id: uuid.UUID) -> str:
        doc = await self._load(doc_id)
        if doc is None:
            log.info("documento %s eliminato prima dell'indicizzazione", doc_id)
            return "skipped"
        await self._set_status(doc_id, "processing")
        path = os.path.join(self.settings.files_root, doc["storage_path"])
        try:
            pages = await asyncio.to_thread(extract, path, doc["extension"])
            chunks = chunk_pages(pages, self.settings.chunk_tokens, self.settings.chunk_overlap)
            if not chunks:
                raise PermanentError("Nessun testo da indicizzare")

            async def embed_and_store() -> None:
                vectors = await embed_texts(self.ai, [c.content for c in chunks], self.settings.embed_batch_size)
                await self._store_chunks(doc_id, chunks, vectors)

            await with_retry(
                embed_and_store, attempts=self.settings.max_attempts, base_delay=self.settings.retry_base_delay_s
            )
        except IntegrityError:
            log.info("documento %s eliminato durante l'indicizzazione", doc_id)
            return "skipped"
        except PermanentError as exc:
            await self._fail(doc_id, str(exc))
            return "error"
        except RetryExhausted as exc:
            await self._fail(doc_id, str(exc))
            return "error"
        except Exception as exc:  # noqa: BLE001
            log.exception("errore inatteso indicizzando %s", doc_id)
            await self._fail(doc_id, describe(exc))
            return "error"
        log.info("documento %s indicizzato (%d chunk)", doc_id, len(chunks))
        await self._notify(doc_id, "indexed", None, len(chunks))
        return "indexed"

    async def _fail(self, doc_id: uuid.UUID, reason: str) -> None:
        log.warning("indicizzazione di %s fallita: %s", doc_id, reason)
        with contextlib.suppress(Exception):
            await self._set_status(doc_id, "error", reason)
        await self._notify(doc_id, "error", reason, 0)

    async def _notify(self, doc_id: uuid.UUID, status: str, reason: str | None, chunks: int) -> None:
        url = self.settings.indexing_webhook_url
        if not url:
            return
        body = json.dumps(
            {
                "event": f"document.{status}",
                "document_id": str(doc_id),
                "status": status,
                "error_reason": reason,
                "chunk_count": chunks,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).encode()
        headers = {"Content-Type": "application/json"}
        if self.settings.webhook_secret:
            sig = hmac.new(self.settings.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
            headers["X-Signature-SHA256"] = sig
        try:
            await self.http.post(url, content=body, headers=headers)
        except httpx.HTTPError as exc:
            log.warning("webhook non consegnato: %s", exc)

    # ------------------------------------------------------------------ coda

    async def on_message(self, message: AbstractIncomingMessage) -> None:
        async with message.process(requeue=False, ignore_processed=True):
            try:
                payload = json.loads(message.body)
                doc_id = uuid.UUID(payload["document_id"])
            except (ValueError, KeyError, TypeError):
                log.error("messaggio non valido scartato: %r", message.body[:200])
                return
            request_id_var.set(payload.get("request_id") or str(uuid.uuid4()))
            await self.process(doc_id)

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                connection = await aio_pika.connect_robust(self.settings.rabbitmq_url, timeout=10)
                break
            except Exception as exc:  # noqa: BLE001
                log.warning("RabbitMQ non disponibile (%s), nuovo tentativo tra 5 s", exc.__class__.__name__)
                await asyncio.sleep(5)
        else:
            return
        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=self.settings.worker_concurrency)
            queue = await channel.declare_queue(self.settings.index_queue, durable=True)
            await queue.consume(self.on_message)
            self.connected = True
            log.info("in ascolto sulla coda %s", self.settings.index_queue)
            await stop.wait()
        self.connected = False

    async def ready(self) -> dict[str, str]:
        checks = {"rabbitmq": "ok" if self.connected else "non connesso"}
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception as exc:  # noqa: BLE001
            checks["database"] = f"errore: {exc.__class__.__name__}"
        return checks

    async def close(self) -> None:
        await self.ai.aclose()
        await self.http.aclose()
        await self.engine.dispose()


async def health_server(worker: Worker, port: int) -> asyncio.base_events.Server:
    """Server HTTP minimo per /health e /ready (RNF-11)."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = (await asyncio.wait_for(reader.readline(), 5)).decode(errors="ignore")
            path = line.split(" ")[1] if " " in line else "/"
            if path.startswith("/ready"):
                checks = await worker.ready()
                ok = all(v == "ok" for v in checks.values())
                body = {"status": "ok" if ok else "degraded", "service": "ingestion-worker", "checks": checks}
                status = "200 OK" if ok else "503 Service Unavailable"
            elif path.startswith("/health"):
                body, status = {"status": "ok", "service": "ingestion-worker"}, "200 OK"
            else:
                body, status = {"status": 404, "title": "Risorsa non trovata"}, "404 Not Found"
            data = json.dumps(body).encode()
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n"
                "Connection: close\r\n\r\n".encode() + data
            )
            await writer.drain()
        except Exception:  # noqa: BLE001
            pass
        finally:
            writer.close()

    return await asyncio.start_server(handle, "0.0.0.0", port)


async def main() -> None:
    settings = get_settings()
    setup_logging("ingestion-worker", os.getenv("LOG_LEVEL", "INFO"))
    worker = Worker(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)
    server = await health_server(worker, settings.health_port)
    try:
        await worker.run(stop)
    finally:
        server.close()
        await worker.close()


if __name__ == "__main__":
    asyncio.run(main())
