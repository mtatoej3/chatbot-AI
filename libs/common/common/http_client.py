"""Client HTTP interno con timeout espliciti e propagazione di X-Request-ID."""

from __future__ import annotations

from typing import Any

import httpx

from .errors import ProblemError
from .logging import REQUEST_ID_HEADER, current_request_id

DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=3.0)


class InternalClient:
    """Wrapper su httpx.AsyncClient per le chiamate tra servizi."""

    def __init__(self, base_url: str, timeout: httpx.Timeout | float = DEFAULT_TIMEOUT) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    @staticmethod
    def headers(extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {REQUEST_ID_HEADER: current_request_id()}
        if extra:
            h.update(extra)
        return h

    async def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = self.headers(kwargs.pop("headers", None))
        try:
            resp = await self._client.request(method, path, headers=headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise ProblemError(504, f"Timeout chiamando {self.base_url}{path}") from exc
        except httpx.HTTPError as exc:
            raise ProblemError(502, f"Servizio {self.base_url} non raggiungibile") from exc
        return resp

    async def json(self, method: str, path: str, **kwargs: Any) -> Any:
        resp = await self.request(method, path, **kwargs)
        if resp.status_code >= 400:
            detail = resp.text
            try:
                detail = resp.json().get("detail", detail)
            except ValueError:
                pass
            raise ProblemError(resp.status_code if resp.status_code < 500 else 502, str(detail))
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def stream(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = self.headers(kwargs.pop("headers", None))
        return self._client.stream(method, path, headers=headers, **kwargs)

    async def aclose(self) -> None:
        await self._client.aclose()
