"""Fabbrica delle app FastAPI: logging, Problem Details, /health e /ready (RNF-11)."""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .errors import install_error_handlers
from .logging import RequestContextMiddleware, setup_logging

ReadyCheck = Callable[[], Awaitable[None]]


def create_app(
    service: str,
    title: str,
    ready_checks: dict[str, ReadyCheck] | None = None,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[Any]] | None = None,
    **kwargs: Any,
) -> FastAPI:
    setup_logging(service, os.getenv("LOG_LEVEL", "INFO"))
    app = FastAPI(title=title, version="1.0.0", lifespan=lifespan, **kwargs)
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    checks = ready_checks or {}

    @app.get("/health", tags=["sistema"], summary="Stato del servizio")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": service}

    @app.get("/ready", tags=["sistema"], summary="Stato delle dipendenze")
    async def ready() -> JSONResponse:
        results: dict[str, str] = {}
        ok = True
        for name, check in checks.items():
            try:
                await check()
                results[name] = "ok"
            except Exception as exc:  # noqa: BLE001
                ok = False
                results[name] = f"errore: {exc.__class__.__name__}"
        return JSONResponse(
            {"status": "ok" if ok else "degraded", "service": service, "checks": results},
            status_code=200 if ok else 503,
        )

    return app
