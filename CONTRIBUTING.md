# Contributing

Thanks for your interest in improving the AI Agent Pipeline! This project is
meant to be a clean, hackable reference for local-first AI automation with
n8n — contributions that keep it small, explainable, and dependency-light are
especially welcome.

## Getting set up

```bash
git clone https://github.com/samishekhalard/ai-agent-pipeline.git
cd ai-agent-pipeline
cp .env.example .env
make install      # create .venv and install Python deps
make up           # boot the full stack
make test-local   # run the test suite in the local venv
```

You do not need a GPU, a Hugging Face token, or any paid services to run the
pipeline end-to-end — the stub summarizer keeps everything offline-friendly.

## Branching and commit style

- Branch from `main` using `feat/…`, `fix/…`, `docs/…`, or `chore/…`.
- One logical change per pull request.
- Conventional-ish commit subjects:
  - `feat(agent): add POST /extract-entities`
  - `fix(classifier): correct softmax normalization`
  - `docs(readme): expand n8n import steps`

## Code style

- Python 3.11+. Use type hints everywhere.
- Google-style docstrings on public functions and classes.
- Prefer small, single-purpose modules. If a file is getting past ~250 lines,
  ask whether it wants to be split.
- Use `loguru` for logs; no `print` in library code.
- No new runtime dependencies without a short rationale in the PR description.

## Tests

- Every new endpoint or processor should come with at least one test in
  `tests/`.
- Tests must pass without a live database, Redis, or GGUF model — use the
  stub paths already in place.
- `make test-local` is the fastest feedback loop; `make test` runs the same
  suite inside the agent container.

## Opening a pull request

1. Confirm `make test-local` is green.
2. Update `CHANGELOG.md` under the `[Unreleased]` section (create it if
   missing).
3. Open the PR with a short summary of the change, a motivation, and — for
   user-visible behavior — a `curl` example or screenshot.

## Reporting bugs

Open an issue with:

- What you ran (exact command or `curl`).
- What you expected.
- What actually happened, including logs (`make logs-agent`).
- Your OS and Docker version.

## Code of conduct

Be kind, assume good intent, and help new contributors get to their first
merged PR. That's it.
