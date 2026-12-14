"""In-memory per-IP sliding-window rate limiting."""

from __future__ import annotations

import asyncio
import math
import threading
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.services.errors import BusyError

DEFAULT_LIMIT = 10
DEFAULT_WINDOW_SECONDS = 600.0
DEFAULT_LLM_CONCURRENCY = 4
DEFAULT_LLM_QUEUE_TIMEOUT_SECONDS = 5.0


class RateLimiter:
    """Track recent hits per key; one process, no persistence."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(
        self,
        key: str,
        *,
        limit: int = DEFAULT_LIMIT,
        window_seconds: float = DEFAULT_WINDOW_SECONDS,
        now: float | None = None,
    ) -> tuple[bool, int]:
        """Return ``(allowed, retry_after_seconds)`` for one request."""

        if limit <= 0 or window_seconds <= 0:
            return True, 0

        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds

        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()

            if len(hits) >= limit:
                retry_after = max(1, math.ceil(hits[0] + window_seconds - current))
                return False, retry_after

            hits.append(current)
            return True, 0

    def reset(self) -> None:
        """Clear all windows; used by tests and local development restarts."""

        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()


class LLMConcurrencyLimiter:
    """Bound concurrent LLM calls with a per-event-loop semaphore."""

    def __init__(
        self,
        limit: int = DEFAULT_LLM_CONCURRENCY,
        acquire_timeout: float = DEFAULT_LLM_QUEUE_TIMEOUT_SECONDS,
    ) -> None:
        self.limit = limit
        self.acquire_timeout = acquire_timeout
        self._semaphores: dict[asyncio.AbstractEventLoop, asyncio.Semaphore] = {}

    def _semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        semaphore = self._semaphores.get(loop)
        if semaphore is None:
            semaphore = asyncio.Semaphore(max(0, self.limit))
            self._semaphores[loop] = semaphore
        return semaphore

    @asynccontextmanager
    async def slot(self, timeout: float | None = None) -> AsyncIterator[None]:
        """Acquire one slot or raise ``BusyError`` after the queue timeout."""

        semaphore = self._semaphore()
        wait = self.acquire_timeout if timeout is None else timeout
        try:
            await asyncio.wait_for(semaphore.acquire(), wait)
        except TimeoutError as exc:
            raise BusyError() from exc
        try:
            yield
        finally:
            semaphore.release()

    def reset(self) -> None:
        """Drop per-loop semaphores; used by tests between cases."""

        self._semaphores.clear()


llm_limiter = LLMConcurrencyLimiter()
