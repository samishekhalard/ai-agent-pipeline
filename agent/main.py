"""FastAPI entrypoint for the AI agent service.

Wires together:

* settings + structured logging (loguru)
* the local LLM client (llama-cpp or stub)
* PostgreSQL persistence (with in-memory fallback)
* a Redis cache for ``/classify`` and ``/process`` results
* a per-IP rate limiter middleware
"""

from __future__ import annotations

import sys
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from loguru import logger

from agent import __version__
from agent.core.cache import RedisCache
from agent.core.config import get_settings
from agent.core.llm_client import LocalLLMClient
from agent.core.models import (
    Classification,
    Entity,
    HealthStatus,
    ProcessRequest,
    ProcessResult,
)
from agent.database.db import get_db
from agent.middleware.rate_limiter import RateLimiterMiddleware
from agent.processors import classifier, summarizer, text_processor


def _configure_logging() -> None:
    """Install a single stderr loguru sink at the configured level."""
    settings = get_settings()
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> "
            "<level>{level: <8}</level> "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>"
        ),
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Warm singletons on startup and log a shutdown banner."""
    _configure_logging()
    settings = get_settings()
    logger.info("Starting {name} v{v}", name=settings.app_name, v=settings.app_version)
    LocalLLMClient.instance()
    RedisCache.instance()
    get_db()
    yield
    logger.info("Shutting down {name}", name=settings.app_name)


settings = get_settings()

app = FastAPI(
    title="AI Agent Pipeline",
    description="Local document processing agent orchestrated by n8n.",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(RateLimiterMiddleware)


# ---------------------------------------------------------------------- #
# Meta endpoints
# ---------------------------------------------------------------------- #
@app.get("/health", response_model=HealthStatus, tags=["meta"])
def health(response: Response) -> HealthStatus:
    """Return cached service health and backend availability.

    The payload is cached for ``cache_health_ttl`` seconds (default 30s)
    to keep load balancers and uptime probes from stampeding Redis and
    Postgres.
    """
    cache = RedisCache.instance()
    cached = cache.get("health", "snapshot")
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return HealthStatus(**cached)

    payload = HealthStatus(
        status="ok",
        service=settings.app_name,
        version=__version__,
        llm_loaded=LocalLLMClient.instance().loaded,
        database_connected=get_db().connected,
    )
    cache.set("health", "snapshot", payload.model_dump(), ttl=settings.cache_health_ttl)
    response.headers["X-Cache"] = "MISS"
    return payload


@app.get("/metrics", tags=["meta"])
def metrics() -> dict[str, Any]:
    """Expose lightweight runtime metrics (cache hit rate, backend state)."""
    cache = RedisCache.instance()
    db = get_db()
    return {
        "service": settings.app_name,
        "version": __version__,
        "cache": cache.stats,
        "database_connected": db.connected,
        "llm_loaded": LocalLLMClient.instance().loaded,
        "rate_limit": {
            "enabled": settings.rate_limit_enabled,
            "requests": settings.rate_limit_requests,
            "window_seconds": settings.rate_limit_window_seconds,
        },
    }


# ---------------------------------------------------------------------- #
# Pipeline endpoints
# ---------------------------------------------------------------------- #
@app.post("/classify", response_model=Classification, tags=["pipeline"])
def classify_endpoint(payload: ProcessRequest, response: Response) -> Classification:
    """Classify a document, using the Redis cache when available."""
    cache = RedisCache.instance()
    key = cache.hash_content("classify:v1", payload.content)
    cached = cache.get("classify", key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return Classification(**cached)

    result = classifier.classify(payload.content)
    cache.set("classify", key, result.model_dump(), ttl=settings.cache_classify_ttl)
    response.headers["X-Cache"] = "MISS"
    return result


@app.post("/summarize", tags=["pipeline"])
def summarize_endpoint(payload: ProcessRequest) -> dict[str, str]:
    """Return an LLM-generated summary of the document."""
    return {"summary": summarizer.summarize(payload.content)}


@app.post("/extract-entities", response_model=list[Entity], tags=["pipeline"])
def extract_entities_endpoint(payload: ProcessRequest) -> list[Entity]:
    """Return entities extracted from the document text."""
    return text_processor.extract_entities(payload.content)


@app.post("/process", response_model=ProcessResult, tags=["pipeline"])
def process_endpoint(payload: ProcessRequest, response: Response) -> ProcessResult:
    """Run classify + summarize + entity extraction and persist the result.

    The full result is cached in Redis (keyed by content hash) for
    ``cache_classify_ttl`` seconds. A cache hit skips the whole pipeline
    and returns the stored row straight from Redis. The ``X-Cache``
    header reflects the outcome.
    """
    cache = RedisCache.instance()
    key = cache.hash_content("process:v1", payload.filename, payload.content)
    cached = cache.get("process", key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return ProcessResult(**cached)

    start = time.perf_counter()
    text = text_processor.normalize_whitespace(payload.content)
    classification = classifier.classify(text)
    entities = text_processor.extract_entities(payload.content)
    summary = summarizer.summarize(text)
    elapsed_ms = int((time.perf_counter() - start) * 1000)

    result = ProcessResult(
        filename=payload.filename,
        classification=classification,
        summary=summary,
        entities=entities,
        processing_time_ms=elapsed_ms,
    )
    stored = get_db().save(result)
    cache.set("process", key, stored.model_dump(), ttl=settings.cache_classify_ttl)
    response.headers["X-Cache"] = "MISS"
    logger.info(
        "Processed {f} as {cls} in {ms}ms",
        f=payload.filename,
        cls=classification.label,
        ms=elapsed_ms,
    )
    return stored


# ---------------------------------------------------------------------- #
# Results browsing
# ---------------------------------------------------------------------- #
@app.get("/results", tags=["results"])
def list_results(limit: int = 50) -> dict[str, list[dict]]:
    """List recently processed documents."""
    return {"results": get_db().list_results(limit=limit)}


@app.get("/results/{result_id}", tags=["results"])
def get_result(result_id: int) -> dict:
    """Fetch a single processed document by id."""
    row = get_db().get_result(result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Result not found")
    return row


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception) -> JSONResponse:
    """Log unexpected errors and return a 500 with a stable shape."""
    logger.exception("Unhandled error: {e}", e=exc)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})
