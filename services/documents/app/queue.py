"""Pubblicazione degli eventi di indicizzazione su RabbitMQ."""

from __future__ import annotations

import json
import logging
import uuid

import aio_pika
from aio_pika.abc import AbstractRobustConnection

from common.logging import current_request_id

log = logging.getLogger("queue")


class IndexQueue:
    def __init__(self, url: str, queue_name: str) -> None:
        self.url = url
        self.queue_name = queue_name
        self._conn: AbstractRobustConnection | None = None

    async def _connection(self) -> AbstractRobustConnection:
        if self._conn is None or self._conn.is_closed:
            self._conn = await aio_pika.connect_robust(self.url, timeout=5)
        return self._conn

    async def publish(self, document_id: uuid.UUID) -> bool:
        """Pubblica l'evento; restituisce False se la coda non è raggiungibile.

        Il documento resta nello stato "caricato" e viene ripubblicato dal
        controllo periodico, quindi non si perde (RNF-10)."""
        body = json.dumps({"document_id": str(document_id), "request_id": current_request_id()}).encode()
        try:
            conn = await self._connection()
            async with conn.channel() as channel:
                await channel.declare_queue(self.queue_name, durable=True)
                await channel.default_exchange.publish(
                    aio_pika.Message(body, delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                                     content_type="application/json"),
                    routing_key=self.queue_name,
                )
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("pubblicazione in coda non riuscita per %s: %s", document_id, exc)
            return False

    async def ping(self) -> None:
        await self._connection()

    async def close(self) -> None:
        if self._conn is not None and not self._conn.is_closed:
            await self._conn.close()
