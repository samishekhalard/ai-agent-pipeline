# n8n Workflow — Document Processing Pipeline

This folder contains the n8n workflow export that drives the document
processing pipeline. It is designed to be imported directly into a
self-hosted n8n instance — no credentials or external services required.

## Nodes

| # | Node | Type | Purpose |
|---|------|------|---------|
| 1 | Webhook Trigger        | `n8n-nodes-base.webhook`         | Accepts `POST /webhook/document` |
| 2 | Call Agent `/process`  | `n8n-nodes-base.httpRequest`     | Forwards the document to the FastAPI agent |
| 3 | Format Response        | `n8n-nodes-base.set`             | Reshapes the agent response |
| 4 | Respond to Webhook     | `n8n-nodes-base.respondToWebhook`| Returns JSON to the caller |

## Import steps

1. Start the stack:
   ```bash
   docker compose up -d
   ```
2. Open n8n at http://localhost:5678 and create your owner account (first
   run only).
3. In the left sidebar click **Workflows → Import from File** and select
   `n8n/workflows/document_pipeline.json`.
4. Open the imported workflow and click **Activate** (top-right toggle).

## Test the pipeline

### Production webhook (after activation)

```bash
curl -X POST http://localhost:5678/webhook/document \
  -H 'Content-Type: application/json' \
  -d '{
        "filename": "contract.txt",
        "content": "This agreement is entered into by the parties hereby. Jurisdiction: Delaware."
      }'
```

### Test webhook (before activation)

Use the path returned by n8n when you click **Execute workflow** — it
will look like `http://localhost:5678/webhook-test/document`.

## Swapping endpoints

The HTTP node points at `http://agent:8001/process`, which is the
service name on the shared Docker network. When running n8n outside
Docker, change it to `http://localhost:8001/process`.
