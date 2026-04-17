"""Redis-backed fixed-window rate limiter for FastAPI.

Policy: ``N`` requests per ``W`` seconds, keyed by the caller's IP. The
window is fixed (not a perfect sliding window) — good enough to stop
runaway clients, cheap to implement with a single ``INCR`` + ``EXPIRE``.

Failure mode: if Redis is unreachable, the limiter fails **open** —
requests are allowed through. The alternative (fail closed) is worse:
a Redis outage would take the API down with it.
"""

from __future__ import annotations

from typing import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware

from agent.core.cache import RedisCache
from agent.core.config import Settings, get_settings


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """Enforce a per-IP request rate using a fixed Redis window."""

    def __init__(self, app, settings: Settings | None = None) -> None:
        super().__init__(app)
        self.settings = settings or get_settings()

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Check the quota, then either forward or short-circuit with 429."""
        settings = self.settings
        if not settings.rate_limit_enabled:
            return await call_next(request)

        path = request.url.path
        if any(path.startswith(p) for p in settings.rate_limit_exempt_paths):
            return await call_next(request)

        client_ip = self._client_ip(request)
        cache = RedisCache.instance()

        window = settings.rate_limit_window_seconds
        limit = settings.rate_limit_requests
        key = settings.cache_key("ratelimit", f"{client_ip}:{window}")

        current = cache.incr_with_ttl(key, window)
        if current is None:
            # Redis unavailable → fail open, but stamp the response anyway.
            response = await call_next(request)
            response.headers["X-RateLimit-Limit"] = str(limit)
            response.headers["X-RateLimit-Remaining"] = "unknown"
            return response

        if current > limit:
            retry_after = cache.ttl(key) or window
            logger.warning(
                "Rate limit exceeded for {ip} on {path} ({cur}/{lim})",
                ip=client_ip,
                path=path,
                cur=current,
                lim=limit,
            )
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "rate limit exceeded",
                    "limit": limit,
                    "window_seconds": window,
                    "retry_after_seconds": retry_after,
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(retry_after),
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(limit - current, 0))
        return response

    @staticmethod
    def _client_ip(request: Request) -> str:
        """Best-effort client IP, honoring ``X-Forwarded-For`` when set."""
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip()
        return request.client.host if request.client else "unknown"
