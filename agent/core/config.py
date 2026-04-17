"""Application settings loaded from environment variables.

Every field is environment-overridable and groups logically into:

* service identity (name, version, bind address)
* storage backends (PostgreSQL, Redis)
* LLM + embeddings (llama-cpp, sentence-transformers)
* caching (TTLs per cache namespace)
* rate limiting (per-IP sliding window)
* observability (log level, metrics toggle)

The whole module is deliberately a single `BaseSettings` class so that
`get_settings()` can be used as a FastAPI dependency or a plain function
call — no hidden global state.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the AI agent service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Service identity
    # ------------------------------------------------------------------ #
    # Human-readable service name surfaced in logs, metrics, and health.
    app_name: str = "ai-agent-pipeline"
    # Semantic version reported by /health and the OpenAPI schema.
    app_version: str = "1.2.0"
    # Bind address for uvicorn. 0.0.0.0 is safe inside Docker.
    host: str = "0.0.0.0"
    # TCP port for the FastAPI server.
    port: int = 8001
    # Log level forwarded to loguru (DEBUG/INFO/WARNING/ERROR).
    log_level: str = "INFO"
    # Environment label used in logs and metrics (dev/staging/prod).
    environment: str = "dev"

    # ------------------------------------------------------------------ #
    # PostgreSQL — results storage
    # ------------------------------------------------------------------ #
    # Full SQLAlchemy-style connection string; overridden by DATABASE_URL.
    database_url: str = Field(
        default="postgresql://pipeline:pipeline@postgres:5432/pipeline",
    )
    # Max connections in the psycopg connection pool.
    database_pool_max_size: int = 5
    # Seconds to wait for the initial connection before falling back to
    # the in-memory store (used in tests and cold boots).
    database_connect_timeout: float = 5.0

    # ------------------------------------------------------------------ #
    # Redis — caching + rate limiting
    # ------------------------------------------------------------------ #
    # Redis connection string (supports redis://, rediss://, unix://).
    redis_url: str = "redis://redis:6379/0"
    # Namespaced prefix applied to every key this service writes.
    redis_key_prefix: str = "aap"
    # If false, the agent never calls Redis (useful for offline CI runs).
    redis_enabled: bool = True
    # Client-side socket timeout; keeps request latency bounded when
    # Redis is flaky.
    redis_socket_timeout: float = 0.5

    # ------------------------------------------------------------------ #
    # LLM — llama-cpp-python (local GGUF)
    # ------------------------------------------------------------------ #
    # Path to a GGUF model file mounted into the container.
    llm_model_path: str = "/app/models/llama-3.2-1b.gguf"
    # Max context window; Llama 3.2 1B handles 4096 but 2048 is snappier.
    llm_context_size: int = 2048
    # CPU threads llama-cpp will use. 4 is a reasonable laptop default.
    llm_threads: int = 4
    # Sampling temperature for summaries — low for factual output.
    llm_temperature: float = 0.2
    # Max tokens generated per summarization call.
    llm_max_tokens: int = 160
    # If true, skip llama-cpp entirely and use the deterministic stub.
    # Flip to false once a GGUF model is in ./models.
    use_stub_llm: bool = True

    # ------------------------------------------------------------------ #
    # Embeddings
    # ------------------------------------------------------------------ #
    # sentence-transformers model used for vector embeddings. 384-d, small.
    embedding_model: str = "all-MiniLM-L6-v2"

    # ------------------------------------------------------------------ #
    # Caching
    # ------------------------------------------------------------------ #
    # Master toggle for all Redis-backed caches.
    cache_enabled: bool = True
    # TTL (seconds) for cached /process and /classify results.
    cache_classify_ttl: int = 3600
    # TTL (seconds) for the cached /health payload.
    cache_health_ttl: int = 30

    # ------------------------------------------------------------------ #
    # Rate limiting (per client IP, sliding window via Redis INCR+EXPIRE)
    # ------------------------------------------------------------------ #
    # Master toggle for the rate-limiter middleware.
    rate_limit_enabled: bool = True
    # Max requests permitted per window, per IP.
    rate_limit_requests: int = 100
    # Window length in seconds.
    rate_limit_window_seconds: int = 60
    # Paths excluded from rate limiting (health, docs, schemas).
    rate_limit_exempt_paths: tuple[str, ...] = (
        "/health",
        "/docs",
        "/openapi.json",
        "/redoc",
    )

    # ------------------------------------------------------------------ #
    # Computed helpers
    # ------------------------------------------------------------------ #
    @property
    def model_file_exists(self) -> bool:
        """Return True if the configured GGUF model file is present."""
        return Path(self.llm_model_path).is_file()

    def cache_key(self, namespace: str, suffix: str) -> str:
        """Build a namespaced Redis key for this service.

        Args:
            namespace: Short identifier (e.g. ``classify``, ``health``).
            suffix: Stable suffix (e.g. a content hash).

        Returns:
            str: ``<prefix>:<namespace>:<suffix>``
        """
        return f"{self.redis_key_prefix}:{namespace}:{suffix}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance.

    Returns:
        Settings: Singleton settings object populated from the environment.
    """
    return Settings()
