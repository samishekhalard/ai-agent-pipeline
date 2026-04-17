"""Tests for the Redis cache fallback behavior."""

from __future__ import annotations

from agent.core.cache import RedisCache


def test_cache_fails_open_when_redis_unavailable():
    cache = RedisCache.instance()
    assert cache.available is False


def test_get_returns_none_on_miss():
    cache = RedisCache.instance()
    assert cache.get("classify", "missing") is None


def test_set_is_noop_without_redis():
    cache = RedisCache.instance()
    # Should not raise even though there is no Redis.
    cache.set("classify", "anything", {"label": "general"}, ttl=60)
    assert cache.get("classify", "anything") is None


def test_hash_content_is_stable_and_short():
    h1 = RedisCache.hash_content("classify:v1", "hello world")
    h2 = RedisCache.hash_content("classify:v1", "hello world")
    assert h1 == h2 and len(h1) == 16


def test_stats_shape():
    cache = RedisCache.instance()
    cache.get("classify", "x")  # miss
    cache.get("classify", "y")  # miss
    stats = cache.stats
    assert stats["misses"] >= 2
    assert 0.0 <= stats["hit_rate"] <= 1.0


def test_rate_limit_incr_fails_open():
    cache = RedisCache.instance()
    assert cache.incr_with_ttl("any-key", 60) is None
