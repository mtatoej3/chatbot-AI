"""Gateway: unico ingresso /api/v1/*, autenticazione, rate limit, routing, CORS, OpenAPI aggregata."""

from __future__ import annotations

import asyncio
import copy
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from common.app import create_app
from common.errors import ProblemError
from common.http_client import InternalClient
from common.security import identity_headers

from .auth import Authenticator, required_scope
from .config import get_settings
from .rate_limit import SlidingWindowLimiter
from .routing import API_PREFIX, is_chat_message, is_public, proxy, resolve

settings = get_settings()

SERVICES = {
    "auth": settings.auth_service_url,
    "chat": settings.chat_service_url,
    "documents": settings.document_service_url,
    "ai": settings.ai_service_url,
}

state: dict[str, Any] = {}
limiter = SlidingWindowLimiter()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    state["http"] = httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=600.0, write=120.0, pool=10.0))
    auth_client = InternalClient(settings.auth_service_url)
    state["auth_client"] = auth_client
    state["authenticator"] = Authenticator(settings, auth_client)
    state["openapi"] = None
    yield
    await state["http"].aclose()
    await auth_client.aclose()


async def _check_services() -> None:
    client: httpx.AsyncClient = state["http"]
    results = await asyncio.gather(
        *(client.get(f"{url}/health", timeout=3.0) for url in SERVICES.values()),
        return_exceptions=True,
    )
    failed = [
        name
        for name, r in zip(SERVICES, results, strict=True)
        if isinstance(r, BaseException) or r.status_code != 200
    ]
    if failed:
        raise RuntimeError(", ".join(failed))


app = create_app(
    "gateway",
    "Piattaforma AI Native - Gateway",
    ready_checks={"services": _check_services},
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "Retry-After"],
)


def _rate_limited(key: str, limit: int) -> None:
    allowed, retry_after = limiter.hit(key, limit)
    if not allowed:
        raise ProblemError(
            429,
            f"Limite di {limit} richieste al minuto superato, riprova tra {retry_after} s",
            retry_after=retry_after,
        )


# --------------------------------------------------------------------------- OpenAPI aggregata

SECURITY_SCHEMES = {
    "bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
    "apiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-API-Key"},
}


async def _aggregate_openapi() -> dict[str, Any]:
    client: httpx.AsyncClient = state["http"]
    spec: dict[str, Any] = {
        "openapi": "3.1.0",
        "info": {
            "title": "Piattaforma AI Native - API v1",
            "version": "1.0.0",
            "description": (
                "API REST per chat, documenti e metadati. Autenticazione con "
                "`Authorization: Bearer <JWT>` (UI) oppure `X-API-Key: <chiave>` (sistemi esterni). "
                "Errori nel formato Problem Details (RFC 9457)."
            ),
        },
        "servers": [{"url": API_PREFIX}],
        "paths": {},
        "components": {"schemas": {}, "securitySchemes": SECURITY_SCHEMES},
        "security": [{"bearerAuth": []}, {"apiKeyAuth": []}],
    }
    for name, url in SERVICES.items():
        try:
            resp = await client.get(f"{url}/openapi.json", timeout=5.0)
            resp.raise_for_status()
        except httpx.HTTPError:
            spec["info"]["description"] += f"\n\n⚠️ Schema di {name} non disponibile."
            continue
        sub = resp.json()
        for path, item in sub.get("paths", {}).items():
            if path.startswith("/internal") or path in ("/health", "/ready"):
                continue
            item = copy.deepcopy(item)
            if ("POST", path) in {("POST", "/auth/login"), ("POST", "/auth/refresh")}:
                for op in item.values():
                    if isinstance(op, dict):
                        op["security"] = []
            spec["paths"][path] = item
        spec["components"]["schemas"].update(sub.get("components", {}).get("schemas", {}))
    spec["paths"]["/tags"] = {
        "get": {
            "tags": ["tag"],
            "summary": "Elenco tag con conteggio d'uso (chat + documenti), per l'autocompletamento",
            "parameters": [
                {"name": "q", "in": "query", "required": False, "schema": {"type": "string"}},
                {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer"}},
            ],
            "responses": {"200": {"description": "Elenco tag"}},
        }
    }
    return spec


@app.get(f"{API_PREFIX}/openapi.json", include_in_schema=False)
async def openapi_json() -> JSONResponse:
    if state.get("openapi") is None or "non disponibile" in str(state["openapi"]["info"]):
        state["openapi"] = await _aggregate_openapi()
    return JSONResponse(state["openapi"])


@app.get(f"{API_PREFIX}/docs", include_in_schema=False)
async def swagger() -> HTMLResponse:
    return get_swagger_ui_html(openapi_url=f"{API_PREFIX}/openapi.json", title="API v1")


# --------------------------------------------------------------------------- /tags aggregato


@app.get(f"{API_PREFIX}/tags", include_in_schema=False)
async def tags(request: Request, q: str | None = None, limit: int = 50) -> JSONResponse:
    principal = await state["authenticator"].authenticate(request)
    principal.require_scope("read")
    _rate_limited(f"p:{principal.user_id}", settings.rate_limit_per_minute)
    client: httpx.AsyncClient = state["http"]
    params: dict[str, Any] = {"limit": min(max(limit, 1), 200)}
    if q:
        params["q"] = q
    headers = identity_headers(principal)
    results = await asyncio.gather(
        client.get(f"{settings.chat_service_url}/internal/tags", params=params, headers=headers),
        client.get(f"{settings.document_service_url}/internal/tags", params=params, headers=headers),
        return_exceptions=True,
    )
    merged: dict[str, dict[str, Any]] = {}
    for source, r in zip(("conversations", "documents"), results, strict=True):
        if isinstance(r, BaseException) or r.status_code != 200:
            continue
        for row in r.json():
            entry = merged.setdefault(row["tag"], {"tag": row["tag"], "count": 0, "conversations": 0, "documents": 0})
            entry[source] += row["count"]
            entry["count"] += row["count"]
    items = sorted(merged.values(), key=lambda e: (-e["count"], e["tag"]))[: params["limit"]]
    return JSONResponse(items)


# --------------------------------------------------------------------------- proxy generico


@app.api_route(
    f"{API_PREFIX}/{{path:path}}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
async def gateway(request: Request, path: str):  # type: ignore[no-untyped-def]
    sub_path = "/" + path
    service = resolve(sub_path)
    if service is None:
        raise ProblemError(404, f"Percorso {API_PREFIX}{sub_path} non trovato")

    principal = None
    if is_public(request.method, sub_path):
        client_ip = request.client.host if request.client else "unknown"
        _rate_limited(f"login:{client_ip}", settings.login_rate_limit_per_minute)
    else:
        principal = await state["authenticator"].authenticate(request)
        principal.require_scope(required_scope(request.method))
        key = f"p:{principal.user_id}"
        _rate_limited(key, settings.rate_limit_per_minute)
        if is_chat_message(request.method, sub_path):
            _rate_limited(f"chat:{principal.user_id}", settings.chat_rate_limit_per_minute)

    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > settings.max_request_bytes:
        raise ProblemError(413, f"Richiesta troppo grande (massimo {settings.max_upload_mb} MB per file)")

    return await proxy(state["http"], SERVICES[service], request, sub_path, principal)
