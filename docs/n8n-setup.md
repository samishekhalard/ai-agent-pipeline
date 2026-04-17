# n8n Setup Guide

Step-by-step walkthrough for importing and activating the document
processing workflow. Takes about five minutes end-to-end.

## Prerequisites

- The full stack is running: `docker compose up -d`.
- n8n is reachable at <http://localhost:5678>.
- The agent responds on `/health`: `curl http://localhost:8001/health`.

If either of those is not true, see [`deployment.md`](deployment.md).

## 1. Create the owner account

On first boot n8n asks you to create an owner account.

> **Screenshot — Owner setup**
>
> *A centered card titled "Set up owner account" with email, first name,
> last name, and password fields, a single "Next" button at the bottom,
> and the n8n logo in the top-left corner.*

Fill in any values — this is a local account, not exposed anywhere.
Click **Next** through the optional survey screens until you land on
the empty dashboard.

## 2. Import the workflow

From the left sidebar, open **Workflows** and click the ellipsis (`…`)
menu → **Import from File**.

> **Screenshot — Import menu**
>
> *The Workflows list page. The ellipsis menu at the top-right is open,
> showing "New workflow", "Import from File", "Import from URL", and
> "Manage tags".*

Select `n8n/workflows/document_pipeline.json` from this repository.

> **Screenshot — Imported workflow**
>
> *A canvas with four nodes in a horizontal chain: "Webhook Trigger"
> (green webhook icon) → "Call Agent /process" (blue HTTP icon) →
> "Format Response" (gray Set icon) → "Respond to Webhook" (green
> reply icon).*

## 3. Review the HTTP Request node

Double-click **Call Agent /process** and confirm the URL is
`http://agent:8001/process`. If n8n is running outside Docker (rare),
change it to `http://localhost:8001/process`.

> **Screenshot — HTTP node inspector**
>
> *A right-side panel showing "Method: POST", "URL:
> http://agent:8001/process", a "Send Headers" toggle set to on with
> one `Content-Type: application/json` row, and a "JSON Body" block.*

Leave the rest of the defaults alone.

## 4. Activate the workflow

Top-right of the canvas, flip the **Active** toggle on.

> **Screenshot — Active toggle**
>
> *The top-right of the workflow canvas. Left of the "Save" button is
> a toggle labeled "Active" that's now filled green.*

n8n now registers `POST /webhook/document` as a production webhook.

## 5. Fire a test request

```bash
curl -X POST http://localhost:5678/webhook/document \
  -H 'Content-Type: application/json' \
  -d '{
        "filename": "contract.txt",
        "content": "This agreement is entered into by the parties hereby. Jurisdiction: Delaware."
      }'
```

Expected response (abbreviated):

```json
{
  "status": "ok",
  "pipeline": "document_pipeline",
  "id": 1,
  "classification": "legal",
  "confidence": 0.93,
  "summary": "This agreement is entered into by the parties hereby...",
  "entities": [ ... ],
  "processing_time_ms": 28
}
```

## 6. Watch executions

Open the workflow and click **Executions** (top bar). You'll see the
successful run with green node ticks and a per-node latency breakdown.

> **Screenshot — Execution detail**
>
> *The execution detail pane. Left column lists each node with a green
> checkmark and a ms latency. Right column shows the node's input and
> output JSON.*

## 7. Troubleshooting

| Symptom | Fix |
|---------|-----|
| `Webhook not registered` | Click **Active** again; production webhooks register on activate. |
| `ECONNREFUSED agent:8001` | Agent container didn't boot. `make logs-agent`. |
| `422 Unprocessable Entity` | Body is missing `filename` or `content`. |
| `429 rate limit exceeded` | Drop below 100 req/min/IP or tune `RATE_LIMIT_REQUESTS` in `.env`. |
| Cold start > 10 s | Large GGUF model; first request pays the load cost. |
