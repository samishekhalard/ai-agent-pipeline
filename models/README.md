# Local LLM Models

This folder is mounted read-only into the `agent` container at
`/app/models`. Drop GGUF model files here to enable real LLM inference.

## Recommended: Llama 3.2 1B Instruct (GGUF)

The pipeline is tuned for a tiny, laptop-friendly model — Llama 3.2 1B —
but any GGUF model compatible with `llama-cpp-python` will work.

### Download

```bash
# Hugging Face CLI (pip install -U "huggingface_hub[cli]")
huggingface-cli download bartowski/Llama-3.2-1B-Instruct-GGUF \
    Llama-3.2-1B-Instruct-Q4_K_M.gguf \
    --local-dir models --local-dir-use-symlinks False

mv models/Llama-3.2-1B-Instruct-Q4_K_M.gguf models/llama-3.2-1b.gguf
```

### Enable the model

1. Edit `.env` and set `USE_STUB_LLM=false`.
2. Restart the agent:
   ```bash
   docker compose restart agent
   ```
3. Verify it loaded:
   ```bash
   curl -s http://localhost:8001/health | jq .llm_loaded
   # → true
   ```

## No model? No problem.

When `USE_STUB_LLM=true` (the default) or the model file is missing, the
agent uses a deterministic extractive summarizer. The whole pipeline —
including n8n, Postgres, entity extraction, and classification — still
works end-to-end.
