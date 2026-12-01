"""ai-service: unico client di Ollama (chat, embedding, suggerimenti)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from common.app import create_app
from common.errors import ProblemError
from common.security import Principal, get_principal, require_admin

from .llm_client import ChatMessage, FakeLLMClient, LLMClient
from .models_config import get_settings
from .ollama_client import OllamaClient, OllamaUnavailable

settings = get_settings()
_state: dict[str, LLMClient] = {}


def build_client() -> LLMClient:
    if settings.llm_fake:
        return FakeLLMClient(dim=settings.embed_dim)
    return OllamaClient(settings)


def get_llm() -> LLMClient:
    return _state["llm"]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    client = build_client()
    _state["llm"] = client
    pull_task = None
    if isinstance(client, OllamaClient) and settings.ollama_pull_on_start:
        pull_task = asyncio.create_task(client.ensure_models())
    yield
    if pull_task and not pull_task.done():
        pull_task.cancel()
    await client.aclose()


async def _check_models() -> None:
    status = await get_llm().status()
    missing = [m for m, ok in status.items() if not ok]
    if missing:
        raise RuntimeError(f"modelli mancanti: {', '.join(missing)}")


app = create_app(
    "ai-service",
    "ai-service",
    ready_checks={"ollama": _check_models},
    lifespan=lifespan,
)


class Msg(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Msg] = Field(min_length=1)
    stream: bool = True


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=256)


class EmbedResponse(BaseModel):
    model: str
    dimensions: int
    embeddings: list[list[float]]


class ConversationSuggestRequest(BaseModel):
    messages: list[Msg]
    user_tags: list[str] = []
    categories: list[str] = []


class ConversationSuggestion(BaseModel):
    title: str
    category: str
    tags: list[str] = []


class TagSuggestRequest(BaseModel):
    text: str
    existing_tags: list[str] = []
    max_tags: int = Field(default=5, ge=1, le=15)


class TagSuggestion(BaseModel):
    tags: list[str]


def _as_messages(msgs: list[Msg]) -> list[ChatMessage]:
    return [ChatMessage(role=m.role, content=m.content) for m in msgs]


@app.post("/internal/chat", tags=["interno"])
async def chat(req: ChatRequest, llm: LLMClient = Depends(get_llm)):  # type: ignore[no-untyped-def]
    messages = _as_messages(req.messages)
    if not req.stream:
        try:
            content = await llm.chat(messages)
        except OllamaUnavailable as exc:
            raise ProblemError(503, str(exc)) from exc
        return {"content": content, "model": llm.chat_model}

    async def ndjson() -> AsyncIterator[bytes]:
        try:
            async for token in llm.chat_stream(messages):
                yield (json.dumps({"token": token}, ensure_ascii=False) + "\n").encode()
            yield (json.dumps({"done": True, "model": llm.chat_model}) + "\n").encode()
        except OllamaUnavailable as exc:
            yield (json.dumps({"error": str(exc)}, ensure_ascii=False) + "\n").encode()

    return StreamingResponse(ndjson(), media_type="application/x-ndjson")


@app.post("/internal/embed", response_model=EmbedResponse, tags=["interno"])
async def embed(req: EmbedRequest, llm: LLMClient = Depends(get_llm)) -> EmbedResponse:
    try:
        vectors = await llm.embed(req.texts)
    except OllamaUnavailable as exc:
        raise ProblemError(503, str(exc)) from exc
    dim = len(vectors[0]) if vectors else 0
    if dim and dim != settings.embed_dim:
        raise ProblemError(
            500,
            f"Il modello {llm.embed_model} produce vettori di dimensione {dim}, "
            f"ma EMBED_DIM={settings.embed_dim}: serve una migrazione e la reindicizzazione",
        )
    return EmbedResponse(model=llm.embed_model, dimensions=dim, embeddings=vectors)


def _clean_tags(raw: object, limit: int) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for t in raw:
        if isinstance(t, str):
            n = " ".join(t.strip().lower().lstrip("#").split())
            if n and len(n) <= 40 and n not in out:
                out.append(n)
    return out[:limit]


@app.post("/internal/suggest/conversation", response_model=ConversationSuggestion, tags=["interno"])
async def suggest_conversation(
    req: ConversationSuggestRequest, llm: LLMClient = Depends(get_llm)
) -> ConversationSuggestion:
    transcript = "\n".join(f"{m.role}: {m.content[:1500]}" for m in req.messages[:6])
    hints = ", ".join(req.user_tags[:50]) or "(nessuno)"
    cats = ", ".join(req.categories[:30])
    cat_rule = (
        f"Scegli la categoria preferibilmente tra: {cats}."
        if cats
        else "Proponi una categoria breve (una o due parole)."
    )
    prompt = (
        "Sei un assistente che organizza conversazioni. Leggi lo scambio seguente e proponi "
        "un titolo conciso in italiano (massimo 8 parole) e una categoria. "
        f"{cat_rule} Usa come indizi i tag già usati dall'utente: {hints}. "
        "Proponi anche fino a 3 tag pertinenti, preferendo quelli esistenti.\n"
        'Rispondi solo con JSON: {"title": "...", "category": "...", "tags": ["..."]}\n\n'
        f"Conversazione:\n{transcript}"
    )
    try:
        data = await llm.generate_json(prompt)
    except OllamaUnavailable as exc:
        raise ProblemError(503, str(exc)) from exc
    title = str(data.get("title") or "").strip().strip('"')[:120] or "Nuova chat"
    category = str(data.get("category") or "").strip().lower()[:60] or "generale"
    return ConversationSuggestion(title=title, category=category, tags=_clean_tags(data.get("tags"), 3))


@app.post("/internal/suggest/tags", response_model=TagSuggestion, tags=["interno"])
async def suggest_tags(req: TagSuggestRequest, llm: LLMClient = Depends(get_llm)) -> TagSuggestion:
    existing = ", ".join(req.existing_tags[:80]) or "(nessuno)"
    prompt = (
        f"Proponi al massimo {req.max_tags} tag brevi in italiano, in minuscolo, che descrivano "
        "il documento seguente. Preferisci i tag esistenti quando pertinenti: "
        f"{existing}.\n"
        'Rispondi solo con JSON: {"tags": ["..."]}\n\n'
        f"Documento:\n{req.text[:6000]}"
    )
    try:
        data = await llm.generate_json(prompt)
    except OllamaUnavailable as exc:
        raise ProblemError(503, str(exc)) from exc
    return TagSuggestion(tags=_clean_tags(data.get("tags"), req.max_tags))


@app.get("/models", tags=["modelli"], summary="Modelli configurati e loro disponibilità")
async def models(
    principal: Principal = Depends(get_principal), llm: LLMClient = Depends(get_llm)
) -> dict:
    require_admin(principal)
    try:
        status = await llm.status()
    except Exception:  # noqa: BLE001
        status = {}
    return {
        "chat_model": llm.chat_model,
        "embed_model": llm.embed_model,
        "embed_dim": settings.embed_dim,
        "available": status,
        "note": "I modelli si cambiano con OLLAMA_CHAT_MODEL e OLLAMA_EMBED_MODEL (RNF-18).",
    }
