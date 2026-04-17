.PHONY: help install up down restart logs logs-agent logs-n8n test test-local \
        shell n8n health setup-db import-workflow fmt lint type clean

PY     ?= python3
VENV   ?= .venv
PIP    := $(VENV)/bin/pip
PYBIN  := $(VENV)/bin/python
OPEN   := $(shell command -v open 2>/dev/null || command -v xdg-open 2>/dev/null)

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
	awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

install:  ## Create venv and install Python deps for local development
	$(PY) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

up:  ## docker compose up -d --build
	docker compose up -d --build
	@echo ""
	@echo "n8n   → http://localhost:5678"
	@echo "agent → http://localhost:8001/health"

down:  ## docker compose down
	docker compose down

restart:  ## Restart the agent service only
	docker compose restart agent

logs:  ## docker compose logs -f
	docker compose logs -f --tail=100

logs-agent:  ## Tail agent logs
	docker compose logs -f --tail=100 agent

logs-n8n:  ## Tail n8n logs
	docker compose logs -f --tail=100 n8n

test:  ## Run pytest inside the agent container
	docker compose exec -T agent pytest -q

test-local:  ## Run pytest in the local venv
	USE_STUB_LLM=true \
	DATABASE_URL=postgresql://pipeline:pipeline@127.0.0.1:1/pipeline \
	REDIS_URL=redis://127.0.0.1:1/0 \
	$(PYBIN) -m pytest -q

shell:  ## Exec into the agent container
	docker compose exec agent /bin/bash

n8n:  ## Open the n8n UI in your browser
	@if [ -n "$(OPEN)" ]; then $(OPEN) http://localhost:5678; \
	else echo "Open http://localhost:5678 manually"; fi

health:  ## curl both health endpoints
	@echo "--- agent ---"
	@curl -fsS http://localhost:8001/health | python3 -m json.tool || true
	@echo "--- n8n ---"
	@curl -fsS http://localhost:5678/healthz || echo "n8n did not respond"

setup-db:  ## Initialize the PostgreSQL schema
	docker compose exec agent python -m scripts.setup_db

import-workflow:  ## Import the bundled n8n workflow
	docker compose exec n8n n8n import:workflow \
		--input=/workflows/document_pipeline.json

fmt:  ## Format code with ruff
	$(PYBIN) -m ruff format agent tests examples scripts

lint:  ## Lint code with ruff
	$(PYBIN) -m ruff check agent tests examples scripts

type:  ## Type-check with mypy
	$(PYBIN) -m mypy agent

clean:  ## Stop services and remove volumes and images
	docker compose down -v --rmi local --remove-orphans
	rm -rf $(VENV) .pytest_cache .ruff_cache .mypy_cache \
		__pycache__ agent/__pycache__ tests/__pycache__ \
		examples/__pycache__ scripts/__pycache__
