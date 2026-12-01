"""Embedding a gruppi di chunk tramite ai-service."""

from __future__ import annotations

from common.http_client import InternalClient


class EmbeddingError(RuntimeError):
    pass


async def embed_texts(client: InternalClient, texts: list[str], batch_size: int = 16) -> list[list[float]]:
    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        resp = await client.request("POST", "/internal/embed", json={"texts": batch})
        if resp.status_code != 200:
            detail = resp.text
            try:
                detail = resp.json().get("detail", detail)
            except ValueError:
                pass
            raise EmbeddingError(f"ai-service {resp.status_code}: {str(detail)[:300]}")
        data = resp.json()["embeddings"]
        if len(data) != len(batch):
            raise EmbeddingError("numero di embedding diverso dal numero di chunk")
        vectors.extend(data)
    return vectors
