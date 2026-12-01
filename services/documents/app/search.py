"""Ricerca per similarità coseno sui chunk (endpoint interno /internal/search)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SearchRequest(BaseModel):
    embedding: list[float] = Field(min_length=1)
    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    top_k: int = Field(default=5, ge=1, le=50)
    # Se valorizzato, limita la ricerca ai documenti di questo proprietario (RNF-07)
    owner_id: uuid.UUID | None = None


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    filename: str
    chunk_index: int
    page: int | None
    content: str
    score: float


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.7g}" for v in values) + "]"


_SQL = text(
    """
    SELECT c.id, c.document_id, d.title, d.filename, c.chunk_index, c.page, c.content,
           1 - (c.embedding <=> CAST(:q AS vector)) AS score
    FROM documents.document_chunks c
    JOIN documents.documents d ON d.id = c.document_id
    WHERE c.document_id = ANY(:ids)
      AND d.status = 'indexed'
      AND (CAST(:owner AS uuid) IS NULL OR d.uploaded_by = CAST(:owner AS uuid))
    ORDER BY c.embedding <=> CAST(:q AS vector)
    LIMIT :k
    """
)


async def similarity_search(session: AsyncSession, req: SearchRequest) -> list[SearchHit]:
    rows = await session.execute(
        _SQL,
        {
            "q": vector_literal(req.embedding),
            "ids": list(req.document_ids),
            "owner": str(req.owner_id) if req.owner_id else None,
            "k": req.top_k,
        },
    )
    return [
        SearchHit(
            chunk_id=r[0],
            document_id=r[1],
            document_title=r[2],
            filename=r[3],
            chunk_index=r[4],
            page=r[5],
            content=r[6],
            score=float(r[7]),
        )
        for r in rows
    ]
