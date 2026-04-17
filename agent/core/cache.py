"""Redis-backed JSON cache with a graceful no-op fallback.

The cache is intentionally *advisory*: if Redis is unreachable or
disabled via configuration, every ``get`` returns ``None`` and every
``set`` is a no-op. Callers can treat the cache as "pure performance
optimization" — never as the source of truth.
"""

from __future__ import annotations

import hashlib
import json
import threading
from typing import Any

from loguru import logger

from agent.core.config import Settings, get_settings


class RedisCache:
    """Small JSON cache backed by Redis with an in-process counter."""

    _instance: "RedisCache | None" = None
    _lock = threading.Lock()

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: Any = None
        self._hits = 0
        self._misses = 0
        self._counter_lock = threading.Lock()
        self._connect()

    @classmethod
    def instance(cls) -> "RedisCache":
        """Return the process-wide cache singleton."""
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @classmethod
    def reset_for_tests(cls) -> None:
        """Drop the singleton so tests can rebuild it with fresh settings."""
        with cls._lock:
            cls._instance = None

    def _connect(self) -> None:
        """Open a Redis client if caching is enabled and the server is up."""
        if not (self.settings.redis_enabled and self.settings.cache_enabled):
            logger.info("Redis cache disabled via settings")
            return
        try:
            import redis

            client = redis.Redis.from_url(
                self.settings.redis_url,
                socket_timeout=self.settings.redis_socket_timeout,
                socket_connect_timeout=self.settings.redis_socket_timeout,
                decode_responses=True,
            )
            client.ping()
            self._client = client
            logger.info("Redis cache ready at {u}", u=self.settings.redis_url)
        except Exception as exc:
            logger.warning("Redis unavailable ({exc}); cache disabled", exc=exc)
            self._client = None

    @property
    def available(self) -> bool:
        """True if Redis is connected and caching is enabled."""
        return self._client is not None

    @property
    def hit_rate(self) -> float:
        """Return the observed hit rate in [0.0, 1.0]."""
        with self._counter_lock:
            total = self._hits + self._misses
            return self._hits / total if total else 0.0

    @property
    def stats(self) -> dict[str, Any]:
        """Snapshot of cache counters for the /health endpoint."""
        with self._counter_lock:
            total = self._hits + self._misses
        return {
            "available": self.available,
            "hits": self._hits,
            "misses": self._misses,
            "total": total,
            "hit_rate": round(self.hit_rate, 4),
        }

    @staticmethod
    def hash_content(*parts: str) -> str:
        """Return a stable short hash for cache keys (SHA-256, 16 hex chars)."""
        h = hashlib.sha256()
        for p in parts:
            h.update(p.encode("utf-8"))
            h.update(b"\x00")
        return h.hexdigest()[:16]

    def get(self, namespace: str, suffix: str) -> Any | None:
        """Fetch and JSON-decode a cached value, or return None on miss."""
        if not self.available:
            self._record_miss()
            return None
        key = self.settings.cache_key(namespace, suffix)
        try:
            raw = self._client.get(key)
        except Exception as exc:
            logger.warning("Redis GET failed ({exc})", exc=exc)
            self._record_miss()
            return None
        if raw is None:
            self._record_miss()
            return None
        self._record_hit()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Cached value for {k} is not JSON; evicting", k=key)
            try:
                self._client.delete(key)
            except Exception:
                pass
            return None

    def set(self, namespace: str, suffix: str, value: Any, ttl: int) -> None:
        """Serialize ``value`` as JSON and write it with ``ttl`` seconds."""
        if not self.available:
            return
        key = self.settings.cache_key(namespace, suffix)
        try:
            self._client.set(key, json.dumps(value, default=str), ex=ttl)
        except Exception as exc:
            logger.warning("Redis SET failed ({exc})", exc=exc)

    def incr_with_ttl(self, key: str, window_seconds: int) -> int | None:
        """Atomically INCR a key and set TTL on first increment.

        Used by the rate limiter. Returns the current counter value, or
        ``None`` when Redis is unavailable (the caller should then allow
        the request — fail open is the right policy for rate limiting).
        """
        if not self.available:
            return None
        try:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = pipe.execute()
            return int(count)
        except Exception as exc:
            logger.warning("Redis INCR failed ({exc}); failing open", exc=exc)
            return None

    def ttl(self, key: str) -> int | None:
        """Return the remaining TTL in seconds for ``key``, or None."""
        if not self.available:
            return None
        try:
            remaining = self._client.ttl(key)
            return int(remaining) if remaining >= 0 else None
        except Exception:
            return None

    def _record_hit(self) -> None:
        with self._counter_lock:
            self._hits += 1

    def _record_miss(self) -> None:
        with self._counter_lock:
            self._misses += 1
