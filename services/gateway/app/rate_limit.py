"""Rate limit a finestra scorrevole in memoria (RNF-08).

Adatto a una singola istanza del gateway; con più repliche va spostato su uno
store condiviso (es. Redis).
"""

from __future__ import annotations

import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    def __init__(self, window_seconds: float = 60.0) -> None:
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str, limit: int, now: float | None = None) -> tuple[bool, int]:
        """Registra una richiesta. Restituisce (consentita, secondi_di_attesa)."""
        t = time.monotonic() if now is None else now
        q = self._hits[key]
        cutoff = t - self.window
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= limit:
            retry_after = max(1, int(q[0] + self.window - t) + 1)
            return False, retry_after
        q.append(t)
        return True, 0

    def cleanup(self) -> None:
        cutoff = time.monotonic() - self.window
        for key in [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]:
            del self._hits[key]
