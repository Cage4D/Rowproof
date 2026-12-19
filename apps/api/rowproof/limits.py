"""Small in-memory rate limits. One process serves the app, so no shared store is needed."""

from __future__ import annotations

import time
from collections import deque

from .errors import RowproofError


class SlidingWindow:
    def __init__(self, limit: int, seconds: float = 60.0) -> None:
        self.limit, self.seconds = limit, seconds
        self._hits: dict[str, deque[float]] = {}

    def hit(self, key: str, message: str) -> None:
        now = time.monotonic()
        if len(self._hits) > 10_000:
            self._hits = {k: d for k, d in self._hits.items() if d and now - d[-1] < self.seconds}
        window = self._hits.setdefault(key, deque())
        while window and now - window[0] >= self.seconds:
            window.popleft()
        if len(window) >= self.limit:
            wait = max(1, round(self.seconds - (now - window[0])))
            raise RowproofError(429, "rate_limited", message, retryable=True, retry_after=wait)
        window.append(now)
