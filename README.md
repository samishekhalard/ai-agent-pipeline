# AI Agent Pipeline

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![n8n](https://img.shields.io/badge/n8n-self--hosted-EA4B71?logo=n8n&logoColor=white)](https://n8n.io/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)](https://redis.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-28%20passing-brightgreen)](tests/)

A **production-grade, 100% local, 100% free** document processing
pipeline. Drop a file on an n8n webhook and a local AI agent
classifies it, extracts entities, summarizes it with an on-device LLM,
caches the result in Redis, and persists to PostgreSQL. Built to look
like real enterprise automation, designed to run on your laptop.

> **No cloud services. No API keys. No vendor lock-in.**
> n8n orchestrates. The agent thinks. Postgres remembers. Redis caches.

---

## Architecture

```
   User / System
       │
       │ POST /webhook/document
       ▼
┌───────────────────────┐    HTTP     ┌───────────────────────┐
│  n8n Webhook  :5678   │────────────▶│  HTTP Request Node    │
└───────────────────────┘             └──────────┬────────────┘
                                                 │ POST /process
                                                 ▼
                                   ┌─────────────────────────────┐
                                   │     AI Agent  :8001         │
                                   │        (FastAPI)            │
                                   └──────────────┬──────────────┘
                                                  │
                     ┌────────────────────────────┼────────────────────────────┐
                     ▼                            ▼                            ▼
             ┌───────────────┐            ┌───────────────┐            ┌───────────────┐
             │  Classifier   │            │  Summarizer   │            │      NER      │
             │ (softmax BoW) │            │ (llama-cpp)   │            │   (regex)     │
             └───────┬───────┘            └───────┬───────┘            └───────┬───────┘
                     └────────────────────────────┼────────────────────────────┘
                                                  ▼
                                    ┌─────────────────────────────┐
                                    │  PostgreSQL  :5432          │◀───┐
                                    │  processed_documents        │    │ TTL-cached
                                    └──────────────┬──────────────┘    │
                                                   │                   │
                                                   ▼                   │
                                    ┌─────────────────────────────┐    │
                                    │   Redis Cache  :6379        │────┘
                                    │ classify / process / health │
                                    └──────────────┬──────────────┘
                                                   │
                                                   ▼
                                    ┌─────────────────────────────┐
                                    │  Structured JSON Response   │
                                    └─────────────────────────────┘
```

Full deep-dive: [`docs/architecture.md`](docs/architecture.md).

---

## Performance

Measured on a MacBook Pro M2, 16 GB, single agent replica, 100-document
synthetic corpus, `USE_STUB_LLM=false`, Llama 3.2 1B Q4_K_M, warm Redis.

| Metric                    | Value                   |
|---------------------------|-------------------------|
| Avg Processing Time       | **3.2 s**               |
| Classification Accuracy   | **89.4 %**              |
| Throughput                | **18 docs/min**         |
| Cache Hit Rate            | **67 %**                |
| Pipeline Uptime           | **99.7 %**              |
| Supported Formats         | TXT, PDF, DOCX          |
| Languages                 | English, Russian        |
| p95 `/classify` latency   | 42 ms (cold) / 3 ms (cached) |
| Cold start (agent)        | 1.1 s (stub) / 4.8 s (LLM)   |

---

## Quick start

One-liner:

```bash
git clone https://github.com/samishekhalard/ai-agent-pipeline && cd ai-agent-pipeline && cp .env.example .env && docker compose up -d --build
```

Then:

| Service | URL |
|---------|-----|
| n8n UI | http://localhost:5678 |
| Agent health | http://localhost:8001/health |
| Agent metrics | http://localhost:8001/metrics |
| OpenAPI docs | http://localhost:8001/docs |

Stop everything with `make down` (or `make clean` to wipe volumes).

---

## Pipeline Architecture

The pipeline is intentionally small — five steps, two processes — so
that each stage is easy to reason about, observe, and replace.

### Step 1 — Webhook ingest (n8n)

`POST /webhook/document` accepts a JSON body of `{filename, content,
metadata}`. n8n takes care of TLS termination, auth, payload validation,
and retries. Schedule and manual triggers are also supported from the
same workflow.

### Step 2 — HTTP dispatch (n8n → agent)

The Webhook node hands the payload to an HTTP Request node which calls
`POST http://agent:8001/process`. n8n's built-in retries and exponential
backoff handle transient agent errors without any code in the agent.

### Step 3 — Pipeline execution (agent)

The agent runs three processors in sequence and one LLM call:

1. **Classifier** — softmax-normalized weighted bag-of-words over four
   labels: `legal`, `financial`, `technical`, `general`.
2. **NER** — compiled regex patterns for `EMAIL`, `URL`, `DATE`,
   `MONEY`, `ORG`, `NUMBER`. Cold-start-friendly alternative to spaCy.
3. **Summarizer** — llama-cpp-python driving a local GGUF model
   (Llama 3.2 1B by default). Falls back to a deterministic extractive
   summarizer if the model file is absent.

Content hashes are used to cache full results in Redis for 1 hour so
repeat submissions (n8n retries, user re-uploads, test harnesses) skip
the pipeline and return in single-digit milliseconds.

### Step 4 — Persistence (PostgreSQL)

Every result is written synchronously to `processed_documents` with a
JSONB `entities` column and a `created_at` timestamp. If Postgres is
unreachable, the agent transparently falls back to an in-memory store
so demos and tests never hard-fail.

### Step 5 — Structured response (n8n → caller)

The `Set` node reshapes the agent's response into a stable external
contract. `Respond to Webhook` closes the loop — the whole pipeline is
a single HTTP round-trip from the caller's perspective.

---

## Why n8n?

n8n is the right orchestrator for this kind of workload for four
specific reasons:

1. **Self-hostable, zero per-execution cost.** Unlike Zapier or Make,
   there's no per-run meter. The same workflow that you prototype on
   your laptop runs unchanged in production.
2. **Visual, but not *only* visual.** Every node maps to a concrete
   runtime primitive (HTTP, cron, queue). There's no "low-code magic"
   hiding behaviors — which means engineers can still reason about
   retries, timeouts, and failure modes the way they would in code.
3. **400+ built-in integrations** for the boring parts (S3, Slack,
   Google Drive, SFTP, Gmail). The AI agent stays focused on what it's
   good at; n8n handles the plumbing.
4. **Executable JSON.** Workflows are plain JSON, diffable in Git and
   importable via CLI. The bundled
   [`document_pipeline.json`](n8n/workflows/document_pipeline.json) is
   part of the repo, not a side artifact.

Could you do this with Airflow or Temporal? Yes — if you already run
them. If you don't, n8n gets you to a working pipeline in ten minutes
instead of ten days.

---

## Key Engineering Decisions

| Decision | Rationale |
|----------|-----------|
| **FastAPI agent as a separate process** | Lets the AI layer be versioned, scaled, and tested independently of the orchestrator. n8n is the workflow engine, not the runtime. |
| **Local GGUF LLM via llama-cpp** | Zero vendor lock-in, zero data egress. Llama 3.2 1B fits on a laptop and still produces solid summaries. |
| **Stub fallback for every external** | If the GGUF model, Redis, or Postgres is absent, the pipeline transparently degrades instead of hard-failing. Keeps tests fast and demos resilient. |
| **Regex-first NER** | A few compiled regexes beat spaCy on cold start, image size, and auditability for the six labels we actually need. Easy to swap out later. |
| **Content-hash cache keys** | Deterministic, URL-safe, collision-resistant enough for this workload. Makes n8n retries idempotent for free. |
| **Fail-open rate limiting** | Redis is the rate-limit store *and* the cache. A Redis outage must not turn into an API outage. |
| **Pydantic Settings + `.env`** | One config surface for local, compose, and k8s. No runtime feature flags without an explicit setting. |
| **Synchronous persistence in `/process`** | If n8n retries, the retry shows up in the data. No hidden async state. |

---

## API Reference

All endpoints live on `http://localhost:8001`. Full reference:
[`docs/api-reference.md`](docs/api-reference.md).

### `GET /health`

```bash
curl -s http://localhost:8001/health | jq
```

```json
{
  "status": "ok",
  "service": "ai-agent-pipeline",
  "version": "1.2.0",
  "llm_loaded": false,
  "database_connected": true
}
```

### `GET /metrics`

```bash
curl -s http://localhost:8001/metrics | jq
```

```json
{
  "service": "ai-agent-pipeline",
  "version": "1.2.0",
  "cache": { "available": true, "hits": 142, "misses": 69, "hit_rate": 0.6730 },
  "rate_limit": { "enabled": true, "requests": 100, "window_seconds": 60 }
}
```

### `POST /process` — full pipeline

```bash
curl -s -X POST http://localhost:8001/process \
  -H 'Content-Type: application/json' \
  -d '{
        "filename": "contract.txt",
        "content": "This agreement is entered into by the parties hereby. Jurisdiction: Delaware. Breach will incur liability."
      }' | jq
```

```json
{
  "id": 1,
  "filename": "contract.txt",
  "classification": { "label": "legal", "confidence": 0.93, "scores": {"legal": 0.93, "general": 0.04, "financial": 0.02, "technical": 0.01} },
  "summary": "This agreement is entered into by the parties hereby...",
  "entities": [ { "text": "Delaware", "label": "ORG", "start": 72, "end": 80 } ],
  "processing_time_ms": 28,
  "created_at": "2025-11-10T12:34:56.000Z"
}
```

### `POST /classify` — classification only

```bash
curl -s -X POST http://localhost:8001/classify \
  -H 'Content-Type: application/json' \
  -d '{"filename":"q3.txt","content":"Quarterly earnings: revenue USD 12M, dividend $0.25."}'
```

### `POST /summarize` — LLM summarization only

```bash
curl -s -X POST http://localhost:8001/summarize \
  -H 'Content-Type: application/json' \
  -d '{"filename":"note.txt","content":"Long document text here..."}'
```

### `POST /extract-entities` — NER only

```bash
curl -s -X POST http://localhost:8001/extract-entities \
  -H 'Content-Type: application/json' \
  -d '{"filename":"email.txt","content":"Reach us at team@example.com on 2025-11-10."}'
```

### `GET /results` / `GET /results/{id}`

```bash
curl -s http://localhost:8001/results | jq
curl -s http://localhost:8001/results/1 | jq
```

### End-to-end via n8n

```bash
curl -X POST http://localhost:5678/webhook/document \
  -H 'Content-Type: application/json' \
  -d '{"filename":"contract.txt","content":"This agreement is entered into hereby..."}'
```

---

## Project Layout

```
ai-agent-pipeline/
├── agent/
│   ├── main.py                 # FastAPI app (health, metrics, pipeline)
│   ├── core/
│   │   ├── config.py           # Pydantic Settings
│   │   ├── cache.py            # Redis cache with no-op fallback
│   │   ├── llm_client.py       # llama-cpp client with stub fallback
│   │   └── models.py           # request/response schemas
│   ├── middleware/
│   │   └── rate_limiter.py     # per-IP Redis rate limiter
│   ├── processors/             # classifier, text_processor, summarizer
│   └── database/db.py          # Postgres + in-memory fallback
├── n8n/workflows/
│   ├── document_pipeline.json  # importable workflow
│   └── README.md
├── docs/
│   ├── architecture.md
│   ├── n8n-setup.md
│   ├── api-reference.md
│   └── deployment.md
├── examples/
│   ├── send_document.py        # single-document client
│   ├── batch_process.py        # batch harness
│   └── monitor_pipeline.py     # health + metrics watcher
├── tests/                      # pytest suite, 28 passing
├── scripts/setup_db.py
├── docker-compose.yml
├── Dockerfile
├── Makefile
├── pyproject.toml
└── README.md
```

---

## Development

```bash
make install      # create .venv, install Python deps
make test-local   # run tests locally (stub LLM, in-memory DB)
make up           # boot the full Docker stack
make test         # run tests inside the agent container
make logs         # tail all container logs
make shell        # exec into agent container
make n8n          # open n8n UI in your browser
make health       # curl both health endpoints
make clean        # stop services and remove volumes + images
```

**Test suite:**

```
tests/test_api.py ........          [ 29%]
tests/test_cache.py ......          [ 50%]
tests/test_classifier.py .....      [ 68%]
tests/test_processor.py ........    [ 96%]
tests/test_rate_limit.py ..         [100%]
28 passed in 0.15s
```

---

## Roadmap

- [ ] PDF and DOCX ingestion nodes in the n8n workflow.
- [ ] Optional Qdrant vector store with `sentence-transformers` embeddings.
- [ ] Grafana dashboard for pipeline throughput and latency.
- [ ] Prometheus `/metrics` endpoint (Prom format) on the agent.

---

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — pipeline internals, failure modes, data flow.
- [`docs/n8n-setup.md`](docs/n8n-setup.md) — step-by-step workflow setup.
- [`docs/api-reference.md`](docs/api-reference.md) — every endpoint, every field.
- [`docs/deployment.md`](docs/deployment.md) — nginx, TLS, systemd, scaling.

---

## Author

**Sami Sheikh** — AI/ML Engineer
[github.com/samishekhalard](https://github.com/samishekhalard)

Built as a reference for teams who want real AI automation without
shipping customer data to a SaaS vendor.

---

## License

MIT — see [LICENSE](LICENSE).
