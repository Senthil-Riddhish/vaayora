---
description: Run every Vaayora quality gate and report pass/fail per factor
---

Run the gates that apply to what exists (skip a side that is not scaffolded yet, and say so).
Do not fix anything in this command — only report.

Backend (`cd backend`, venv active):
- `ruff check .` and `ruff format --check .`
- `mypy --strict app/`
- `pytest -q --cov=app` (thresholds: ≥ 85 % overall, ≥ 95 % `compute/` and `llm/privacy.py`)
- `pip-audit -r requirements.txt`

Frontend (`cd frontend`):
- `npm run lint`, `npm run typecheck`, `npm test -- --run` (includes vitest-axe + en/hi key parity)
- `npm run build` and report initial JS size (budget ≤ 200 KB gzip)
- `npm audit --omit=dev --audit-level=high`

Repo:
- `gitleaks git --redact --no-banner`
- `python3 scripts/check_env.py`

Report as a table: Code quality · Security · Efficiency · Testing · Accessibility · Problem fit,
each ✅ / ❌ with the failing command and a one-line reason.
