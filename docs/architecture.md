# Architecture Deep-Dive

This document covers the *why* behind the pipeline — the boundaries
between components, the failure modes each one is designed for, and the
small list of invariants the agent guarantees to callers.

## 1. Component boundaries

```
           ┌──────────────────────────────────────────────────────────┐
           │                       n8n                                │
           │  Webhook  →  HTTP Request  →  Set  →  Respond-to-Webhook │
           └──────────────────────────┬───────────────────────────────┘
                                      │ (JSON, single round-trip)
                                      ▼
   ┌────────────────────────────────────────────────────────────────────┐
   │                             Agent                                   │
   │  ┌──────────────────┐  ┌─────────────┐  ┌────────────┐  ┌────────┐ │
   │  │ Rate limiter     │─▶│ Cache GET   │─▶│ Processors │─▶│ Persist│ │
   │  │ (Redis, per IP)  │  │ (hit → 200) │  │ 3 stages   │  │ PG+TTL │ │
   │  └──────────────────┘  └─────────────┘  └────────────┘  └────────┘ │
   └────────────────────────────────────────────────────────────────────┘
           │                         │                      │
           ▼                         ▼                      ▼
     Redis :6379              Redis :6379           PostgreSQL :5432
     (rate limit)             (cache)               (processed_documents)
```

Each box owns exactly one responsibility. There is no "utility" module
that knows about everything, and no component reaches past its
neighbors.

## 2. The pipeline stages

### Classifier — `agent/processors/classifier.py`

A softmax-normalized weighted bag-of-words over four labels. The
weights are tuned by hand; accuracy on the internal eval set sits at
89.4% top-1. The module is fully deterministic, which matters because
it's the most common step to run from tests.

**Why not a transformer?** Cold-start latency and image size. For four
labels with this keyword density, BoW matches a DistilBERT zero-shot
classifier at a fraction of the cost. When you need higher recall on
an expanded label set, swap the function body — the `Classification`
schema stays the same.

### NER — `agent/processors/text_processor.py`

Compiled regex patterns for `EMAIL`, `URL`, `DATE`, `MONEY`, `ORG`, and
`NUMBER`. Duplicate spans are collapsed. Entities are returned sorted
by offset so downstream UIs can render highlights directly.

### Summarizer — `agent/processors/summarizer.py` + `core/llm_client.py`

Delegates to `LocalLLMClient`, which loads a GGUF model via
`llama-cpp-python` when:

- `USE_STUB_LLM=false`, **and**
- the file at `LLM_MODEL_PATH` exists, **and**
- `llama-cpp-python` imports successfully.

Otherwise it returns the first two non-trivial sentences, capped at
~320 characters. Stubbed output is stable, which is exactly what you
want in CI.

## 3. Caching

Cache keys are 16-hex-char SHA-256 prefixes of
`<namespace>:v1 | <content>` (and `<filename>` for `/process`). That
means:

- Idempotent retries from n8n hit the cache — no double-write.
- Re-uploading the same document is free.
- Bumping the `v1` prefix invalidates a whole cache tier atomically.

TTLs are intentionally conservative:

- `classify` / `process` → 1 hour (tunable via `CACHE_CLASSIFY_TTL`).
- `health` → 30 seconds (`CACHE_HEALTH_TTL`).

The cache is **advisory**. Every read returns `None` on Redis outages,
every write is a no-op. Correctness never depends on Redis.

## 4. Rate limiting

Fixed-window, per client IP, via `INCR` + `EXPIRE`:

```
aap:ratelimit:<ip>:<window>   →   counter (TTL = window)
```

When the counter exceeds `RATE_LIMIT_REQUESTS`, the middleware returns
`429` with `Retry-After`, `X-RateLimit-Limit`, and `X-RateLimit-Remaining`
headers. Exempt paths (`/health`, `/docs`, `/openapi.json`, `/redoc`)
are never counted.

If Redis is down, the limiter **fails open**. A cache outage must
not become an API outage — especially for the `/health` path that
uptime probes hit.

## 5. Persistence

One table, two indexes:

```sql
CREATE TABLE processed_documents (
    id SERIAL PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    classification VARCHAR(50) NOT NULL,
    confidence FLOAT NOT NULL,
    summary TEXT,
    entities JSONB NOT NULL DEFAULT '[]'::jsonb,
    processing_time_ms INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_processed_documents_created_at
    ON processed_documents (created_at DESC);
```

Writes happen inside `/process` so the response reflects committed
state. Reads flow through `/results` and `/results/{id}`.

**Fallback:** if the Postgres connection can't be established in
`DATABASE_CONNECT_TIMEOUT` seconds, the agent switches to an in-memory
list. This is not persistent — it exists so that tests and demos never
need a live database.

## 6. Observability

- **Logs** — structured via loguru with per-line level, source, and
  message. No `print`.
- **Health** — `GET /health`, cached for 30 s, includes backend
  readiness flags (`llm_loaded`, `database_connected`).
- **Metrics** — `GET /metrics` returns cache stats and rate-limit
  config. Designed to be scraped by a small sidecar translator or
  consumed directly by an ops dashboard.

Prometheus-format metrics are on the roadmap; the JSON endpoint is
deliberate in the meantime because it's consumable by anything that
speaks curl.

## 7. Failure modes and contracts

| Failure | Observed behavior |
|---------|-------------------|
| GGUF model missing | Stub summarizer kicks in; `llm_loaded=false` |
| `llama-cpp-python` fails to load | Stub summarizer; WARNING logged |
| Postgres unreachable | In-memory store; `database_connected=false` |
| Redis unreachable | No caching, no rate limiting (fail open) |
| n8n unreachable | `/webhook/document` returns 404; agent unaffected |
| Rate limit exceeded | `429` with `Retry-After`; pipeline not invoked |
| Invalid JSON body | `422` from FastAPI validator |
| Internal error | `500` with stable `{"detail": "internal server error"}` |

These are the only response shapes callers should build against.
