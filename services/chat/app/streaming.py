"""Server-Sent Events: formattazione degli eventi e lettura dello stream NDJSON di ai-service."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from common.errors import ProblemError
from common.http_client import InternalClient


def sse_event(event: str, data: Any) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    lines = "".join(f"data: {line}\n" for line in payload.splitlines() or [""])
    return f"event: {event}\n{lines}\n".encode()


def wants_sse(accept: str | None) -> bool:
    return bool(accept) and "text/event-stream" in accept.lower()  # type: ignore[union-attr]


class GenerationError(RuntimeError):
    pass


async def stream_tokens(ai: InternalClient, messages: list[dict[str, str]]) -> AsyncIterator[dict[str, Any]]:
    """Restituisce dict {"token": str} e, alla fine, {"done": True, "model": str}."""
    try:
        async with ai.stream("POST", "/internal/chat", json={"messages": messages, "stream": True}) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode(errors="replace")
                raise GenerationError(f"ai-service ha risposto {resp.status_code}: {body[:300]}")
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                data = json.loads(line)
                if "error" in data:
                    raise GenerationError(str(data["error"]))
                yield data
    except ProblemError as exc:
        raise GenerationError(exc.detail) from exc
    except GenerationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise GenerationError(f"Generazione interrotta: {exc.__class__.__name__}") from exc
