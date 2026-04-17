# API Reference

Base URL: `http://localhost:8001` (direct) or `http://localhost:5678/webhook/...` (through n8n).

All responses are JSON. All request bodies are JSON with
`Content-Type: application/json`.

---

## Authentication

None out of the box. Put the service behind nginx with TLS + basic auth
for any deployment you expose beyond localhost — see
[`deployment.md`](deployment.md).

## Rate limiting

100 requests per 60 seconds per client IP (configurable via
`RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS`). Exceeding the
limit returns `429` with `Retry-After`. Exempt paths: `/health`,
`/docs`, `/openapi.json`, `/redoc`.

## Common headers

| Header | Meaning |
|--------|---------|
| `X-Cache` | `HIT` when the response came from Redis, `MISS` otherwise. |
| `X-RateLimit-Limit` | Configured request cap per window. |
| `X-RateLimit-Remaining` | Requests left in the current window. |
| `Retry-After` | Seconds until the limiter resets (on 429 only). |

---

## `GET /health`

Returns a cached health snapshot (TTL 30s).

### Response `200`

| Field | Type | Description |
|-------|------|-------------|
| `status` | string | `"ok"` while the service is running. |
| `service` | string | Application name. |
| `version` | string | Semantic version. |
| `llm_loaded` | bool | True if a real GGUF model is in memory. |
| `database_connected` | bool | True if the Postgres pool is live. |

```bash
curl -s http://localhost:8001/health
```

---

## `GET /metrics`

Runtime counters. Not Prometheus format (yet).

### Response `200`

```json
{
  "service": "ai-agent-pipeline",
  "version": "1.2.0",
  "cache": {
    "available": true,
    "hits": 142,
    "misses": 69,
    "total": 211,
    "hit_rate": 0.6730
  },
  "database_connected": true,
  "llm_loaded": false,
  "rate_limit": { "enabled": true, "requests": 100, "window_seconds": 60 }
}
```

---

## `POST /process`

Run the full pipeline: classify + extract entities + summarize + persist.

### Request body

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `filename` | string (1–255) | yes | Used for storage and display. |
| `content` | string (≥ 1 char) | yes | Raw document text. |
| `metadata` | object | no | Passed through unchanged. |

### Response `200`

See `ProcessResult` in `agent/core/models.py`. Shape:

```json
{
  "id": 1,
  "filename": "contract.txt",
  "classification": {
    "label": "legal",
    "confidence": 0.93,
    "scores": {"legal": 0.93, "general": 0.04, "financial": 0.02, "technical": 0.01}
  },
  "summary": "...",
  "entities": [
    {"text": "Delaware", "label": "ORG", "start": 72, "end": 80}
  ],
  "processing_time_ms": 28,
  "created_at": "2025-11-10T12:34:56.000Z"
}
```

### Errors

- `422` — request body failed validation.
- `429` — rate limit exceeded.
- `500` — unhandled error; see agent logs.

### Example

```bash
curl -s -X POST http://localhost:8001/process \
  -H 'Content-Type: application/json' \
  -d '{"filename":"contract.txt","content":"This agreement is entered into hereby. Jurisdiction: Delaware."}'
```

---

## `POST /classify`

Classification only. Cached.

### Response `200`

```json
{
  "label": "legal",
  "confidence": 0.93,
  "scores": {"legal": 0.93, "general": 0.04, "financial": 0.02, "technical": 0.01}
}
```

### Example

```bash
curl -s -X POST http://localhost:8001/classify \
  -H 'Content-Type: application/json' \
  -d '{"filename":"q3.txt","content":"Quarterly earnings: revenue USD 12M."}'
```

---

## `POST /summarize`

LLM summarization only.

### Response `200`

```json
{ "summary": "Quarterly earnings of USD 12M reflect strong performance." }
```

### Example

```bash
curl -s -X POST http://localhost:8001/summarize \
  -H 'Content-Type: application/json' \
  -d '{"filename":"note.txt","content":"Long document text here..."}'
```

---

## `POST /extract-entities`

Regex-based NER.

### Response `200`

An array of `{text, label, start, end}` entries. Labels: `EMAIL`,
`URL`, `DATE`, `MONEY`, `ORG`, `NUMBER`.

### Example

```bash
curl -s -X POST http://localhost:8001/extract-entities \
  -H 'Content-Type: application/json' \
  -d '{"filename":"email.txt","content":"Reach us at team@example.com on 2025-11-10."}'
```

---

## `GET /results`

List the most recently processed documents.

### Query parameters

| Name | Type | Default | Notes |
|------|------|---------|-------|
| `limit` | int | 50 | Upper bound on rows returned. |

### Response `200`

```json
{ "results": [ { "id": 1, "filename": "contract.txt", "classification": "legal", ... } ] }
```

---

## `GET /results/{id}`

Fetch a single result.

### Responses

- `200` — matching row.
- `404` — no row with that id.

```bash
curl -s http://localhost:8001/results/1
```

---

## Via n8n

The production webhook proxies through n8n's Webhook → HTTP → Set →
Respond nodes. Same request body as `POST /process`.

```bash
curl -X POST http://localhost:5678/webhook/document \
  -H 'Content-Type: application/json' \
  -d '{"filename":"contract.txt","content":"..."}'
```
