import asyncio
import math
import time
from collections import deque

from fastapi import Request

from app.core.exceptions import RateLimitExceeded


class SlidingWindowRateLimiter:
    def __init__(self, window_seconds: int = 60) -> None:
        self._window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def check(self, key: str, limit: int) -> int | None:
        now = time.monotonic()
        async with self._lock:
            timestamps = self._requests.setdefault(key, deque())
            cutoff = now - self._window_seconds
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= limit:
                return max(1, math.ceil(self._window_seconds - (now - timestamps[0])))
            timestamps.append(now)
            return None


async def enforce_auth_rate_limit(request: Request) -> None:
    settings = request.app.state.settings
    if not settings.rate_limit_enabled:
        return
    client_host = request.client.host if request.client is not None else "unknown"
    key = f"{client_host}:{request.url.path}"
    retry_after = await request.app.state.auth_rate_limiter.check(
        key,
        settings.auth_rate_limit_per_minute,
    )
    if retry_after is not None:
        raise RateLimitExceeded(retry_after)


async def enforce_certificate_verification_rate_limit(request: Request) -> None:
    settings = request.app.state.settings
    if not settings.rate_limit_enabled:
        return
    client_host = request.client.host if request.client is not None else "unknown"
    key = f"{client_host}:/api/certificates/verify"
    retry_after = await request.app.state.auth_rate_limiter.check(
        key,
        settings.auth_rate_limit_per_minute,
    )
    if retry_after is not None:
        raise RateLimitExceeded(retry_after)
