"""Client Ollama: chat in streaming, embedding, generazioni JSON (titolo/tag)."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator

import httpx

from .llm_client import ChatMessage, parse_json_loose
from .models_config import Settings

log = logging.getLogger("ollama")


class OllamaUnavailable(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.chat_model = settings.ollama_chat_model
        self.embed_model = settings.ollama_embed_model
        self._client = httpx.AsyncClient(
            base_url=settings.ollama_base_url.rstrip("/"),
            timeout=httpx.Timeout(settings.ollama_timeout_s, connect=5.0),
        )

    def _options(self) -> dict:
        return {"temperature": self.settings.chat_temperature}

    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        payload = {
            "model": self.chat_model,
            "messages": messages,
            "stream": True,
            "options": self._options(),
            "keep_alive": self.settings.ollama_keep_alive,
        }
        try:
            async with self._client.stream("POST", "/api/chat", json=payload) as resp:
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode(errors="replace")
                    raise OllamaUnavailable(f"Ollama ha risposto {resp.status_code}: {body[:300]}")
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        raise OllamaUnavailable(str(data["error"]))
                    token = data.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if data.get("done"):
                        break
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"Ollama non raggiungibile: {exc.__class__.__name__}") from exc

    async def chat(self, messages: list[ChatMessage]) -> str:
        parts = [t async for t in self.chat_stream(messages)]
        return "".join(parts)

    async def generate_json(self, prompt: str) -> dict:
        payload = {
            "model": self.chat_model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2},
            "keep_alive": self.settings.ollama_keep_alive,
        }
        try:
            resp = await self._client.post("/api/generate", json=payload)
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"Ollama non raggiungibile: {exc.__class__.__name__}") from exc
        if resp.status_code >= 400:
            raise OllamaUnavailable(f"Ollama ha risposto {resp.status_code}: {resp.text[:300]}")
        return parse_json_loose(resp.json().get("response", ""))

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            resp = await self._client.post(
                "/api/embed",
                json={"model": self.embed_model, "input": texts, "keep_alive": self.settings.ollama_keep_alive},
            )
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"Ollama non raggiungibile: {exc.__class__.__name__}") from exc
        if resp.status_code >= 400:
            raise OllamaUnavailable(f"Ollama ha risposto {resp.status_code}: {resp.text[:300]}")
        return resp.json()["embeddings"]

    async def _installed(self) -> set[str]:
        resp = await self._client.get("/api/tags", timeout=5.0)
        resp.raise_for_status()
        names: set[str] = set()
        for m in resp.json().get("models", []):
            name = m.get("name", "")
            names.add(name)
            if name.endswith(":latest"):
                names.add(name.removesuffix(":latest"))
        return names

    async def status(self) -> dict[str, bool]:
        installed = await self._installed()
        return {m: m in installed for m in (self.chat_model, self.embed_model)}

    async def ensure_models(self) -> None:
        """Scarica i modelli mancanti al primo avvio (può richiedere minuti)."""
        try:
            installed = await self._installed()
        except httpx.HTTPError as exc:
            log.warning("Ollama non raggiungibile, pull rimandato: %s", exc)
            return
        for model in (self.embed_model, self.chat_model):
            if model in installed:
                continue
            log.info("download del modello %s in corso", model)
            try:
                resp = await self._client.post(
                    "/api/pull", json={"model": model, "stream": False}, timeout=httpx.Timeout(3600.0)
                )
                resp.raise_for_status()
                log.info("modello %s pronto", model)
            except httpx.HTTPError as exc:
                log.error("download del modello %s fallito: %s", model, exc)

    async def aclose(self) -> None:
        await self._client.aclose()
