"""Interfaccia LLMClient e implementazione finta deterministica per i test (§8)."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import AsyncIterator
from typing import Protocol, TypedDict


class ChatMessage(TypedDict):
    role: str
    content: str


class LLMClient(Protocol):
    chat_model: str
    embed_model: str

    def chat_stream(self, messages: list[ChatMessage]) -> AsyncIterator[str]: ...

    async def chat(self, messages: list[ChatMessage]) -> str: ...

    async def generate_json(self, prompt: str) -> dict: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...

    async def status(self) -> dict[str, bool]: ...

    async def aclose(self) -> None: ...


_WORD = re.compile(r"\w+", re.UNICODE)


class FakeLLMClient:
    """Client deterministico: nessuna rete, stesse risposte a parità di input."""

    def __init__(self, dim: int = 768) -> None:
        self.dim = dim
        self.chat_model = "fake-chat"
        self.embed_model = "fake-embed"

    def _answer(self, messages: list[ChatMessage]) -> str:
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        has_context = any("[Fonte " in m["content"] for m in messages if m["role"] == "system")
        prefix = "Secondo i documenti [Fonte 1], " if has_context else ""
        return f"{prefix}risposta di prova a: {last_user.strip()[:200]}"

    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        for token in re.findall(r"\S+\s*", self._answer(messages)):
            yield token

    async def chat(self, messages: list[ChatMessage]) -> str:
        return self._answer(messages)

    async def generate_json(self, prompt: str) -> dict:
        words = [w.lower() for w in _WORD.findall(prompt) if len(w) > 4][:3]
        return {
            "title": " ".join(words).capitalize() or "Nuova chat",
            "category": "generale",
            "tags": words,
        }

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for word in _WORD.findall(text.lower()):
            h = int.from_bytes(hashlib.sha256(word.encode()).digest()[:8], "big")
            vec[h % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def status(self) -> dict[str, bool]:
        return {self.chat_model: True, self.embed_model: True}

    async def aclose(self) -> None:
        return None


def parse_json_loose(raw: str) -> dict:
    """Estrae il primo oggetto JSON da una risposta del modello."""
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                return data if isinstance(data, dict) else {}
            except json.JSONDecodeError:
                return {}
    return {}
