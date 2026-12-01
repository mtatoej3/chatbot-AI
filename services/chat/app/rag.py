"""Orchestrazione RAG: embedding della domanda -> ricerca nei documenti allegati -> prompt."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from common.http_client import InternalClient

from .config import Settings
from .prompt import HistoryMessage, RetrievedChunk, build_messages, sources_from_chunks

log = logging.getLogger("rag")


@dataclass
class PreparedPrompt:
    messages: list[dict[str, str]]
    sources: list[dict[str, Any]]


async def embed_question(ai: InternalClient, question: str) -> list[float]:
    data = await ai.json("POST", "/internal/embed", json={"texts": [question]})
    return data["embeddings"][0]


async def retrieve(
    ai: InternalClient,
    documents: InternalClient,
    question: str,
    document_ids: list[uuid.UUID],
    owner_id: uuid.UUID,
    top_k: int,
) -> list[RetrievedChunk]:
    if not document_ids:
        return []
    embedding = await embed_question(ai, question)
    hits = await documents.json(
        "POST",
        "/internal/search",
        json={
            "embedding": embedding,
            "document_ids": [str(d) for d in document_ids],
            "top_k": top_k,
            "owner_id": str(owner_id),
        },
    )
    return [RetrievedChunk.from_hit(h) for h in hits]


async def prepare(
    settings: Settings,
    ai: InternalClient,
    documents: InternalClient,
    history: list[HistoryMessage],
    question: str,
    document_ids: list[uuid.UUID],
    owner_id: uuid.UUID,
) -> PreparedPrompt:
    chunks = await retrieve(ai, documents, question, document_ids, owner_id, settings.rag_top_k)
    messages = build_messages(
        settings.system_prompt,
        history,
        question,
        chunks,
        max_history=settings.history_messages,
        char_budget=settings.history_char_budget,
    )
    return PreparedPrompt(messages=messages, sources=sources_from_chunks(chunks, settings.source_excerpt_chars))


async def lookup_documents(documents: InternalClient, ids: list[uuid.UUID]) -> dict[str, dict[str, Any]]:
    """Restituisce i documenti ancora esistenti, indicizzati per id (stringa)."""
    if not ids:
        return {}
    rows = await documents.json("POST", "/internal/documents/lookup", json={"ids": [str(i) for i in ids]})
    return {str(r["id"]): r for r in rows}
