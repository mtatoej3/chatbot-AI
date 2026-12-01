"""Retry automatico: 3 tentativi, poi stato "errore" con il motivo (RNF-10)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")
log = logging.getLogger("retry")


class PermanentError(Exception):
    """Errore non recuperabile (file corrotto, formato senza testo): niente retry."""


class RetryExhausted(Exception):
    def __init__(self, attempts: int, last: BaseException) -> None:
        super().__init__(f"Fallito dopo {attempts} tentativi: {describe(last)}")
        self.attempts = attempts
        self.last = last


def describe(exc: BaseException) -> str:
    msg = str(exc).strip()
    return f"{exc.__class__.__name__}: {msg}" if msg else exc.__class__.__name__


async def with_retry(
    fn: Callable[[], Awaitable[T]],
    attempts: int = 3,
    base_delay: float = 5.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    last: BaseException | None = None
    for attempt in range(1, attempts + 1):
        try:
            return await fn()
        except PermanentError:
            raise
        except Exception as exc:  # noqa: BLE001
            last = exc
            log.warning("tentativo %d/%d fallito: %s", attempt, attempts, describe(exc))
            if attempt < attempts:
                await sleep(base_delay * 2 ** (attempt - 1))
    assert last is not None
    raise RetryExhausted(attempts, last)
