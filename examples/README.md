# Examples

Small, self-contained scripts you can run against a live pipeline.

| Script | What it does |
|--------|--------------|
| [`send_document.py`](send_document.py) | Send a single document through the n8n webhook (or directly to the agent with `--direct`) and print the JSON response. |
| [`batch_process.py`](batch_process.py) | Walk a directory of documents, process them concurrently, and write a CSV summary. |
| [`monitor_pipeline.py`](monitor_pipeline.py) | Tail `/health` and `/metrics` at a configurable interval, exit non-zero on repeated failures. |

## Requirements

```bash
pip install httpx
```

That's it — the examples are pure Python and only depend on `httpx`.

## Quick demos

```bash
# 1. Single document via n8n
python examples/send_document.py sample.txt

# 2. Batch a folder, 4 workers, write a CSV
python examples/batch_process.py ./corpus --concurrency 4 --output runs.csv

# 3. Live health + cache hit rate
python examples/monitor_pipeline.py --interval 5
```
