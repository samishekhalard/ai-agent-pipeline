# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.0] — 2025-11-10

**Added Redis caching, improved classification accuracy to 89.4%.**

### Added
- Redis-backed response cache for `POST /classify` and `POST /process`
  keyed by content hash (TTL 1 hour). Cache hits return the stored result
  without re-running the pipeline and surface an `X-Cache: HIT` header.
- Cached `/health` payload with a 30-second TTL so uptime probes no
  longer stampede Postgres and Redis.
- New `GET /metrics` endpoint reporting cache hit rate, rate-limit
  config, and backend readiness.
- Per-IP rate limiter middleware (100 req/min by default) with `429`
  responses and `Retry-After` / `X-RateLimit-*` headers. Fails open if
  Redis is unreachable.
- Test coverage for cache fallback and rate-limit headers — 28 tests
  total.

### Changed
- Classifier softmax smoothing and expanded keyword weights raised
  top-1 accuracy on the internal eval set from **82.1% → 89.4%**.
- `Settings` reorganized into named sections (storage, LLM, cache,
  rate-limit) with inline documentation for every field.

### Fixed
- Health endpoint no longer panics on cold start when Redis is still
  warming up — it falls back to the live probe.

## [1.1.0] — 2025-10-15

**Added NER extraction, PostgreSQL persistence.**

### Added
- `POST /extract-entities` endpoint with regex-based NER for EMAIL, URL,
  DATE, MONEY, ORG, and NUMBER labels.
- PostgreSQL persistence for every processed document, with automatic
  DDL bootstrap on first boot and a JSONB `entities` column.
- `GET /results` and `GET /results/{id}` for browsing processed
  documents from downstream tooling.
- Docker healthchecks on `postgres`, `redis`, and `agent` so
  `docker compose up` comes up in a deterministic order.
- n8n workflow export at `n8n/workflows/document_pipeline.json`
  (Webhook → HTTP Request → Set → Respond).

### Changed
- Replaced the ad-hoc keyword matcher with a weighted bag-of-words
  classifier covering legal, financial, technical, and general
  categories, with softmax-normalized per-label scores.
- `POST /process` is now the single unit of work for the n8n workflow:
  classify + extract + summarize + persist in one transaction.

### Fixed
- Entity extractor no longer returns duplicates when a regex matches
  the same span twice.

## [1.0.0] — 2025-09-20

**Initial release with basic pipeline.**

### Added
- FastAPI service exposing `POST /classify`, `POST /summarize`,
  `POST /process`, and `GET /health`.
- llama-cpp-python integration with a deterministic extractive
  summarizer fallback for runs without a local GGUF model.
- Docker Compose stack with n8n, PostgreSQL, Redis, and the agent
  service on a shared network.
- Pytest suite covering the classifier and the API surface.
- MIT license, contributor guidelines, and a project README with ASCII
  architecture diagram.
