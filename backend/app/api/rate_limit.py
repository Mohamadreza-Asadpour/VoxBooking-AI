"""Rate limiting middleware.

* Default backend: in-memory sliding window (single process).
* When ``VOXBOOKING_REDIS_URL`` is set, a Redis fixed-window counter is used so
  multi-worker deployments share the limit; Redis failures fail open (with a
  logged warning) rather than taking the API down.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

EXEMPT_PATHS = ("/api/v1/health", "/docs", "/openapi.json", "/redoc")
WINDOW_SECONDS = 60


class MemoryRateLimiter:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._lock = threading.Lock()
        self._hits: dict[str, deque] = defaultdict(lambda: deque(maxlen=per_minute * 3))

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            while bucket and now - bucket[0] > WINDOW_SECONDS:
                bucket.popleft()
            if len(bucket) >= self.per_minute:
                retry_after = max(1, int(WINDOW_SECONDS - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, 0


class RedisRateLimiter:
    def __init__(self, url: str, per_minute: int) -> None:
        import redis

        self.per_minute = per_minute
        self.client = redis.Redis.from_url(url, socket_timeout=1.5, decode_responses=True)

    def allow(self, key: str) -> tuple[bool, int]:
        try:
            window = int(time.time()) // WINDOW_SECONDS
            redis_key = f"voxbooking:rl:{key}:{window}"
            count = self.client.incr(redis_key)
            if count == 1:
                self.client.expire(redis_key, WINDOW_SECONDS + 5)
            if count > self.per_minute:
                return False, WINDOW_SECONDS
            return True, 0
        except Exception as exc:
            logger.warning("rate limiter redis failure (fail-open): %s", exc)
            return True, 0


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings | None = None) -> None:
        super().__init__(app)
        self.settings = settings or get_settings()
        if self.settings.redis_url:
            self.limiter = RedisRateLimiter(self.settings.redis_url, self.settings.rate_limit_per_minute)
        else:
            self.limiter = MemoryRateLimiter(self.settings.rate_limit_per_minute)

    async def dispatch(self, request: Request, call_next):
        if not self.settings.rate_limit_enabled:
            return await call_next(request)
        path = request.url.path
        if path in EXEMPT_PATHS or not path.startswith("/api/"):
            return await call_next(request)
        client = request.client.host if request.client else "unknown"
        allowed, retry_after = self.limiter.allow(client)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "too many requests; slow down",
                        "details": {"retry_after_seconds": retry_after},
                    }
                },
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)


__all__ = ["MemoryRateLimiter", "RateLimitMiddleware", "RedisRateLimiter"]
