"""Costruzione del prompt: istruzioni di sistema, storico recente, chunk con riferimenti."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class HistoryMessage:
    role: str
    content: str


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: str
    document_title: str
    filename: str
    chunk_id: str
    chunk_index: int
    page: int | None
    content: str
    score: float

    @classmethod
    def from_hit(cls, hit: dict[str, Any]) -> RetrievedChunk:
        return cls(
            document_id=str(hit["document_id"]),
            document_title=hit.get("document_title") or hit.get("filename", ""),
            filename=hit.get("filename", ""),
            chunk_id=str(hit["chunk_id"]),
            chunk_index=int(hit["chunk_index"]),
            page=hit.get("page"),
            content=hit["content"],
            score=float(hit.get("score", 0.0)),
        )


def format_context(chunks: list[RetrievedChunk]) -> str:
    blocks = []
    for i, c in enumerate(chunks, start=1):
        where = f", pagina {c.page}" if c.page else ""
        blocks.append(f"[Fonte {i}] Documento: \"{c.document_title}\"{where}\n{c.content.strip()}")
    return "\n\n".join(blocks)


def trim_history(history: list[HistoryMessage], max_messages: int, char_budget: int) -> list[HistoryMessage]:
    """Tiene gli ultimi messaggi entro il numero massimo e il budget di caratteri."""
    recent = [m for m in history if m.role in ("user", "assistant")][-max_messages:]
    kept: list[HistoryMessage] = []
    used = 0
    for m in reversed(recent):
        if used + len(m.content) > char_budget and kept:
            break
        kept.append(m)
        used += len(m.content)
    return list(reversed(kept))


def build_messages(
    system_prompt: str,
    history: list[HistoryMessage],
    question: str,
    chunks: list[RetrievedChunk],
    max_history: int = 20,
    char_budget: int = 12000,
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if chunks:
        messages.append(
            {
                "role": "system",
                "content": (
                    "Estratti dei documenti allegati alla conversazione. Usali per rispondere e cita "
                    "ogni informazione con il riferimento [Fonte N] corrispondente.\n\n" + format_context(chunks)
                ),
            }
        )
    for m in trim_history(history, max_history, char_budget):
        messages.append({"role": m.role, "content": m.content})
    messages.append({"role": "user", "content": question})
    return messages


def sources_from_chunks(chunks: list[RetrievedChunk], excerpt_chars: int = 400) -> list[dict[str, Any]]:
    return [
        {
            "ref": i,
            "document_id": c.document_id,
            "document_title": c.document_title,
            "filename": c.filename,
            "chunk_id": c.chunk_id,
            "chunk_index": c.chunk_index,
            "page": c.page,
            "score": round(c.score, 4),
            "excerpt": c.content[:excerpt_chars],
        }
        for i, c in enumerate(chunks, start=1)
    ]
