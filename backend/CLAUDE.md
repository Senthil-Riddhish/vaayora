# backend/CLAUDE.md

Loaded when working in `backend/`. Root `CLAUDE.md` rules still apply; quality gates are in
`docs/WORKFLOW.md` §5.

## Layering
- `orchestrator/` → may call `tools/`, `compute/`, `llm/`, `db/`, `rag/`.
- `compute/` is **pure**: no I/O, no network, no DB, no LLM. Inputs and outputs are Pydantic models.
- `tools/` does external I/O only: no business logic, no LLM calls.
- `llm/` is the only package that calls AI providers (own small OpenAI-style client on httpx,
  `llm/client.py`; no LiteLLM, decided 2026-11-28). Everything else goes through `llm/gateway.py`.
- No upward imports (e.g. `compute` must never import `orchestrator`).

## Patterns
- Every external call: `httpx.AsyncClient` with an explicit timeout, retry with backoff (only on
  timeouts/429/5xx), a typed error (`ToolError` subclass), and a fallback in the caller.
- Settings only via `app.config.get_settings()`. Never `os.environ` elsewhere. Never log settings.
- AQI values carry `source: str` and `observed_at: datetime (UTC)`; compute `is_stale` (> 2 h).
- Indian AQI (CPCB NAQI) is computed in `compute/` from concentrations; label units in names.
- Health data path: decrypt only in the request that needs it → `llm/privacy.py` → Groq or template.
- Prompts are files in `app/orchestrator/prompts/`; load them, don't inline them.
- Language: structured endpoints return codes + numbers (the frontend translates them).
  `/chat` takes `language` (`en` | `hi`, default `en`) and replies in it — LLM and template
  answers and the health disclaimer all exist in both languages. Never spend an extra LLM call
  on translation.
- Heavy imports (fastembed, pandas, sklearn) are lazy inside functions to keep cold start fast.

## Tests
- `tests/` mirrors `app/`. respx for HTTP, JSON fixtures in `tests/fixtures/`.
- Unmocked network calls must fail the test. Live tests use `@pytest.mark.live` and are skipped by default.
- Coverage: ≥ 85 % overall, ≥ 95 % `compute/` and `llm/privacy.py`.

## Commands
```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
pytest -q --cov=app
ruff check . && ruff format . && mypy --strict app/
pip-audit
```
