"""Routing e proxy verso auth, chat, document e ai-service."""

from __future__ import annotations

from dataclasses import dataclass

import httpx
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import StreamingResponse

from common.errors import ProblemError
from common.logging import REQUEST_ID_HEADER, current_request_id
from common.security import IDENTITY_HEADERS, Principal, identity_headers

API_PREFIX = "/api/v1"

HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
}

# Percorsi pubblici (nessuna autenticazione richiesta)
PUBLIC_ROUTES = {("POST", "/auth/login"), ("POST", "/auth/refresh")}


@dataclass(frozen=True)
class Route:
    prefix: str
    service: str


ROUTES: tuple[Route, ...] = (
    Route("/auth", "auth"),
    Route("/api-keys", "auth"),
    Route("/users", "auth"),
    Route("/conversations", "chat"),
    Route("/documents", "documents"),
    Route("/models", "ai"),
)


def resolve(path: str) -> str | None:
    """Restituisce il nome del servizio per un percorso già privato di /api/v1."""
    if path.startswith("/internal") or "/internal/" in path:
        return None
    for route in ROUTES:
        if path == route.prefix or path.startswith(route.prefix + "/"):
            return route.service
    return None


def is_public(method: str, path: str) -> bool:
    return (method.upper(), path) in PUBLIC_ROUTES


def is_chat_message(method: str, path: str) -> bool:
    return method.upper() == "POST" and path.startswith("/conversations/") and path.endswith("/messages")


def build_upstream_headers(request: Request, principal: Principal | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    for name, value in request.headers.items():
        lname = name.lower()
        if lname in HOP_BY_HOP or lname in IDENTITY_HEADERS or lname == "x-api-key":
            continue
        if lname == "authorization":
            continue
        headers[name] = value
    headers[REQUEST_ID_HEADER] = current_request_id()
    if principal is not None:
        headers.update(identity_headers(principal))
    return headers


async def proxy(
    client: httpx.AsyncClient,
    base_url: str,
    request: Request,
    path: str,
    principal: Principal | None,
    body: bytes | None = None,
) -> StreamingResponse:
    url = httpx.URL(base_url.rstrip("/") + path, query=request.url.query.encode())
    has_body = request.headers.get("content-length", "0") != "0" or "transfer-encoding" in request.headers
    content = body if body is not None else (request.stream() if has_body else None)
    upstream_req = client.build_request(
        request.method,
        url,
        headers=build_upstream_headers(request, principal),
        content=content,
    )
    try:
        upstream = await client.send(upstream_req, stream=True)
    except httpx.TimeoutException as exc:
        raise ProblemError(504, "Il servizio non ha risposto in tempo") from exc
    except httpx.HTTPError as exc:
        raise ProblemError(502, "Servizio non raggiungibile") from exc

    response_headers = {
        k: v for k, v in upstream.headers.items() if k.lower() not in HOP_BY_HOP
    }
    if upstream.headers.get("content-type", "").startswith("text/event-stream"):
        response_headers["Cache-Control"] = "no-cache"
        response_headers["X-Accel-Buffering"] = "no"
    return StreamingResponse(
        upstream.aiter_raw(),
        status_code=upstream.status_code,
        headers=response_headers,
        background=BackgroundTask(upstream.aclose),
    )
