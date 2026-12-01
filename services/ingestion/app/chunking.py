"""Divisione del testo in chunk (proposta SRS: ~800 token con 100 di sovrapposizione).

I token sono stimati dalle parole (1 parola ≈ 1,3 token per l'italiano), così il
chunking non dipende dal tokenizer del modello.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .extract import PageText

TOKENS_PER_WORD = 1.3
_WS = re.compile(r"[ \t\f\v]+")


@dataclass(frozen=True)
class Chunk:
    index: int
    content: str
    page: int | None
    token_count: int


def estimate_tokens(text: str) -> int:
    return round(len(text.split()) * TOKENS_PER_WORD)


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _WS.sub(" ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def chunk_pages(pages: list[PageText], chunk_tokens: int = 800, overlap_tokens: int = 100) -> list[Chunk]:
    if overlap_tokens >= chunk_tokens:
        raise ValueError("la sovrapposizione deve essere minore della dimensione del chunk")
    words_per_chunk = max(1, int(chunk_tokens / TOKENS_PER_WORD))
    overlap_words = int(overlap_tokens / TOKENS_PER_WORD)
    step = max(1, words_per_chunk - overlap_words)

    # (parola, pagina) mantenendo gli a capo come parte della parola successiva
    words: list[tuple[str, int | None]] = []
    for p in pages:
        for line in _normalize(p.text).split("\n"):
            tokens = line.split(" ")
            for i, w in enumerate(tokens):
                if w:
                    words.append((("\n" if i == 0 and words else "") + w, p.page))

    chunks: list[Chunk] = []
    start = 0
    while start < len(words):
        window = words[start : start + words_per_chunk]
        content = " ".join(w for w, _ in window).replace(" \n", "\n").strip()
        if content:
            chunks.append(
                Chunk(
                    index=len(chunks),
                    content=content,
                    page=window[0][1],
                    token_count=estimate_tokens(content),
                )
            )
        if start + words_per_chunk >= len(words):
            break
        start += step
    return chunks
