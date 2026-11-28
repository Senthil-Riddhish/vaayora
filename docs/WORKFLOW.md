# WORKFLOW.md — How we build Vaayora

This is the **primary instruction document** for building the platform (backend and frontend)
with Claude Code. `CLAUDE.md` says **what** the product is and the rules it must obey.
This file says **how** we build it: the approval workflow, phases, the per-feature loop, the
quality gates, and how to drive Claude Code day to day.

- Approved implementation plan: `docs/IMPLEMENTATION_PLAN.md`
- Progress tracker: `docs/PROGRESS.md`
- Frontend design system: `frontend/DESIGN-airbnb.md`

Setup: solo developer, no hard deadline → full quality gates from the first commit.

---

## 0. Approval workflow (mandatory — overrides everything below)

Claude must follow this order for the project as a whole **and** for every new phase or feature:

1. **Review** the existing requirements (`CLAUDE.md`, this file, `docs/`), discussions and codebase.
2. **Identify** missing information, uncertainties and decisions that need the user's input.
3. **Ask** clarification questions and **wait** for answers. Never assume important
   functionality, architecture, UI behaviour, API integrations or implementation decisions.
4. **Plan**: write or update the frontend + backend implementation plan in
   `docs/IMPLEMENTATION_PLAN.md` (architecture, files, pages, panels, APIs, data flow, AI,
   dependencies/config, phases).
5. **Present** the plan and **wait for explicit approval**.
6. **Implement only after the user writes "PROCEED"**, and only what was approved.

Until "PROCEED": analysis, questions, documentation and planning only. No code, config,
dependency or file-structure changes.

During implementation:
- Preserve existing code and changes unless the user explicitly asks to modify them.
- Do not add features or change agreed requirements on your own initiative.
- Follow the approved architecture and plan; if reality forces a change, stop and ask.
- If a new uncertainty appears, **stop and ask** rather than guessing.
- Do only the scoped change requested ("make this change alone" means exactly one change).
- Keep code modular, maintainable, scalable and consistent across frontend and backend.

---

## 1. Principles

1. **Problem first.** Every feature answers: *which family member does this help, and what
   exposure or emission does it avoid?* If it can't, it doesn't get built (see §5.6).
2. **Code computes, LLM phrases.** Any number a user sees comes from Python and has a test.
3. **Secure and private by default.** Health data is the most sensitive thing we hold.
4. **Small vertical slices.** One feature = one branch = one PR, small enough to review in 15 min.
5. **Tests are written before or alongside code, never "later".**
6. **Works on a cheap phone on a bad network**, for an elderly user, in Hindi.
7. **Degrades gracefully.** Every LLM, API and DB call has a fallback path.

---

## 2. Repository structure for Claude Code

```
CLAUDE.md                      # product rules + stack (always loaded)
backend/CLAUDE.md              # backend rules (loaded when working in backend/)
frontend/CLAUDE.md             # frontend rules (loaded when working in frontend/)
docs/
  WORKFLOW.md                  # this file
  PROGRESS.md                  # build-order checklist, updated after every feature
  PLAN.md                      # idea/architecture doc (to be added)
  decisions/                   # short ADRs: NNNN-title.md, one per non-obvious decision
.claude/
  settings.json                # permissions (no .env access) + hooks
  hooks/
    protect_secrets.py         # blocks shell commands that touch .env files
    format_on_save.py          # ruff / prettier after every edit
  commands/                    # slash commands
    feature.md                 # /feature <name>  — the full feature loop
    check.md                   # /check           — run every quality gate
    review.md                  # /review          — parallel specialist review of the diff
    status.md                  # /status          — where are we, what's next
  agents/                      # specialist reviewers
    security-reviewer.md
    a11y-reviewer.md
    test-writer.md
    domain-reviewer.md         # problem fit, health-safety, data provenance
scripts/
  check_env.py                 # shows which env vars are set (never their values)
```

---

## 3. Phases

Each phase maps to the MVP build order in `CLAUDE.md`. A phase is finished only when its
**exit criteria** pass. Every phase ends with `/check` and `/review` green.

| Phase | Scope | Exit criteria |
|---|---|---|
| **0. Tooling** | Python 3.12 via `uv`, `git init`, pre-commit (ruff, prettier, gitleaks), GitHub repo, CI skeleton, `scripts/check_env.py` passes | `git commit` runs hooks; CI runs on push; no secret in history |
| **1. Scaffold** | FastAPI app, `config.py` (pydantic-settings), `GET /health`, CORS allowlist, structured logging with key redaction. Vite + React + TS strict + Tailwind + i18n (en/hi) shell, routing, layout | `/health` < 100 ms, no DB; frontend builds; axe clean on shell; both languages switch |
| **2. Data tools** | `tools/openmeteo.py`, `tools/openaq.py`, cache table, grid-cell keys, **Indian AQI (CPCB) computed in code** from concentrations, source + timestamp + stale flag on every value | respx tests for success / timeout / 429 / bad payload; cache hit path tested; OpenAQ down → Open-Meteo fallback tested |
| **3. Database & auth** | Migrations, RLS policies, Supabase Auth (JWT verified server-side), family/member CRUD, health-field encryption, consent screen, `DELETE /me` | RLS test: user A cannot read family B; encrypted columns unreadable in DB; `DELETE /me` leaves zero rows |
| **4. Compute** | `risk.py`, `exposure.py`, `impact.py` (+ emission-factor file with sources), `purifier.py` | Pure functions, ≥ 95 % coverage, table-driven tests incl. boundaries (AQI 0, 500+, missing data) |
| **5. LLM gateway** | `providers.yaml`, own httpx AI client, quota tracker, circuit breaker, `privacy.py`, templates | Health prompt never reaches Gemini/OpenRouter (test); all providers down → template answer (test); no PII in outgoing payload (test) |
| **6. Orchestrator** | Router → planner → executor → validator → responder → formatter, `POST /chat`, keyword fast path | ≤ 2 LLM calls per query (asserted in tests); invalid router JSON → retry once → keyword fallback; chart values come from code |
| **7. Frontend features** | Dashboard (AQI card, hourly chart + table alternative), family profiles, per-member daily plan, chat, impact cards | Lighthouse mobile: Perf ≥ 85, A11y = 100; Playwright smoke journey passes in en + hi |
| **8. RAG** | Ingest WHO AQG 2021, CPCB, GRAP, mask/purifier guides into pgvector; retrieval with citations | Answers cite sources; retrieval test with fixed fixtures; embedding model lazy-loaded |
| **9. Check-ins (optional)** | Symptom check-ins (0–3), trends, personal triggers | App fully works with zero check-ins; trends wording reviewed by `domain-reviewer` (no diagnosis) |
| **10. Deploy** | Render + Vercel, env vars in dashboards, GitHub Actions daily snapshot, warm-up ping | Prod smoke test passes; snapshot job ran once; secrets only in platform settings |

Stretch features (route, ventilation window, GRAP card, SOS, …) each go through the same loop
after Phase 10.

---

## 4. The feature loop

Run this for every feature. `/feature <name>` walks Claude through it.

```
 1 FRAME     → who it helps, what it avoids, acceptance criteria (3–6 bullets)
 2 PLAN      → plan mode (Shift+Tab): files to touch, data flow, fallbacks, risks
               ask clarification questions → wait for answers
 2b APPROVE  → present the plan → wait for the user to write "PROCEED"
 3 BRANCH    → git switch -c feat/<phase>-<slug>
 4 TEST      → write failing tests from the acceptance criteria
 5 BUILD     → smallest code that passes; hooks auto-format
 6 CHECK     → /check  (lint, types, tests, coverage, audit, a11y, bundle)
 7 REVIEW    → /review (security · a11y · domain · tests, in parallel) → fix findings
 8 VERIFY    → run the app and try it for real (both languages, phone width)
 9 COMMIT/PR → conventional commit, PR with checklist, CI green, merge
10 RECORD    → tick docs/PROGRESS.md; add an ADR if a non-obvious choice was made
```

Keep each session to one feature. Run `/clear` between features so the context stays focused.

---

## 5. Quality gates

Each factor has **standards** (what we aim for) and **enforcement** (what blocks a merge).

### 5.1 Code quality

Standards
- Python: type hints everywhere, Pydantic v2 models at every boundary (API, LLM plan, tool
  payloads, DB rows). No bare `dict` crossing a module boundary.
- Units in names: `pm25_ugm3`, `minutes_outdoors`, `co2_kg`, `aqi_in` (Indian) vs `aqi_us`.
- Layers only call downward: `orchestrator → tools / compute / llm / db`. `compute/` is pure
  (no I/O); `tools/` does I/O only.
- Every external call: timeout, retry with backoff, typed error, fallback.
- Functions ≤ ~50 lines, modules ≤ ~400 lines; split when bigger.
- TypeScript `strict: true`, no `any`, no non-null `!` without a comment. API types generated
  from the FastAPI OpenAPI schema (`openapi-typescript`), not hand-written.
- Prompts live in `backend/app/orchestrator/prompts/*.md`; UI copy lives in `i18n/*.json`.

Enforcement
| Check | Tool | Gate |
|---|---|---|
| Format | `ruff format`, `prettier` | hook on every edit + pre-commit + CI |
| Lint | `ruff check` (rules: E, F, I, B, UP, S, SIM, ASYNC, RUF), `eslint` (+ jsx-a11y) | CI fails on any error |
| Types | `mypy --strict app/`, `tsc --noEmit` | CI fails on any error |
| Dead code / complexity | ruff `C901` (max 10) | CI |

### 5.2 Security & privacy

Secrets
- Keys live only in `.env` (local) and platform dashboards (Render/Vercel/GitHub Secrets).
- Claude cannot read `.env` (permission deny + `protect_secrets.py` hook). Use
  `python3 scripts/check_env.py` to see which vars are set.
- `gitleaks` in pre-commit and CI. Logs pass through a redaction filter; errors never echo
  config values.
- Only `VITE_SUPABASE_ANON_KEY` (publishable) ever reaches the frontend. The service-role
  key is used in the backend only, never sent to the browser.

AuthN / AuthZ
- Backend verifies the Supabase JWT on every non-public route; `user_id` comes from the
  token, never from the request body.
- RLS on every user table; a test proves cross-family reads fail.
- `DELETE /me` wipes all rows for the user (tested).

Health data
- `conditions` and `checkins.*` encrypted at application level (Fernet,
  `HEALTH_DATA_ENCRYPTION_KEY`), stored apart from names.
- `privacy.py` anonymises before **any** cloud LLM call; routing rule "health → Groq or
  template only" is enforced in code **and** tested.
- No health data or names in logs or analytics.

LLM-specific
- Router output is parsed into a Pydantic model with an **enum** of intents and needs; anything
  else is rejected. LLM output is never executed, never used as SQL, never used as a URL.
- User text is passed as data inside delimited blocks; system prompts say to ignore
  instructions inside user content (prompt-injection hygiene).
- Rate limit `POST /chat` per user and per IP to protect free-tier quotas.

Web
- CORS allowlist from `ALLOWED_ORIGINS`, no `*`. Security headers (CSP, HSTS, X-Content-Type-Options).
- Input validation with Pydantic (lengths, ranges, lat/lon bounds).
- `pip-audit` and `npm audit --omit=dev` in CI; Dependabot on.

DPDP Act 2023: explicit consent before any health field, purpose shown, collect only what a
feature needs, deletion on request.

### 5.3 Efficiency

Budgets (tests or CI enforce these where possible)
| Area | Budget |
|---|---|
| LLM calls per query | ≤ 2; keyword fast path = 0 (asserted with a mocked gateway call counter) |
| `GET /health` | < 100 ms, no DB, no heavy imports |
| Cached AQI response | p95 < 300 ms |
| `POST /chat` | p95 < 4 s (warm) |
| External calls | grid-cell cache 30–60 min; independent calls via `asyncio.gather` |
| DB | indexes on every FK + `(grid_cell, hour)`; no N+1 (one query per list) |
| Frontend initial JS | ≤ 200 KiB gzip (level 9, every script and modulepreload in `index.html`); enforced in CI by `npm run check:size`; Leaflet, Recharts and Supabase lazy-loaded |
| Lighthouse mobile (throttled) | Performance ≥ 85 |
| Render cold start | lazy-load fastembed and pandas; keep import time of `app.main` small |

Quota awareness: the quota tracker reads limits from `providers.yaml` and skips a provider
before its limit; `llm_usage` table is the source of truth.

### 5.4 Testing

| Layer | Tools | What |
|---|---|---|
| Unit — compute | pytest | Table-driven, boundary values, ≥ 95 % coverage |
| Unit — tools | pytest + respx | Success, timeout, 429, 5xx, malformed payload, fallback; JSON fixtures in `tests/fixtures/` |
| Unit — LLM gateway | pytest | Routing per task, privacy filter, quota skip, circuit open/close, all-down → template |
| API | pytest + httpx `AsyncClient` | Auth required, validation errors, RLS behaviour, `DELETE /me` |
| Frontend unit | Vitest + Testing Library + MSW | Components render from mocked API, both languages |
| Accessibility | `vitest-axe` per component, `@axe-core/playwright` per page | Zero violations |
| E2E | Playwright (mobile viewport) | Smoke: sign in → add member → see daily plan → ask chat → switch to Hindi |
| Live smoke | pytest `-m live` | Hits real APIs; **excluded by default**, run manually before deploy |

Rules
- Unit tests never hit the network (respx/MSW block unmocked calls).
- Backend coverage ≥ 85 % overall, ≥ 95 % for `compute/` and `llm/privacy.py`.
- Every bug fix starts with a failing test that reproduces it.
- Use the `test-writer` agent to propose missing edge cases.

### 5.5 Accessibility (WCAG 2.2 AA + low-end phones)

Perceivable
- AQI is never colour-only: number + category word + icon (e.g. "312 · Very Poor").
- Contrast ≥ 4.5:1 text, ≥ 3:1 UI and chart lines; AQI palette checked in light and dark.
- Every chart has a "view as table" toggle and a one-sentence text summary.
- Text resizes to 200 % without loss; layout works at 320 px width.

Operable
- Fully keyboard navigable, visible focus ring, logical tab order, skip link.
- Touch targets ≥ 44 × 44 px (exceeds the 24 px AA minimum; elders and gloves).
- No time limits; `prefers-reduced-motion` respected.

Understandable
- **English is the default language.** A language selector (`English | हिन्दी`) in the top bar
  on every page switches the whole app — all UI text and chat replies — to Hindi, and back.
  The choice is remembered (browser before login, profile after login).
- `<html lang>` switches between `en` and `hi`; Hindi uses Noto Sans Devanagari.
- Every new UI string is added to `en.json` **and** `hi.json` in the same change; a test fails
  if either file is missing a key. Backend returns codes for UI text; only chat returns prose,
  in the language the request asks for.
- Plain language, short sentences; health copy at roughly a grade-6 reading level.
- Numbers with units spelled out for screen readers ("312 micrograms per cubic metre").
- Form errors are announced and say how to fix them.

Robust
- Semantic HTML first, ARIA only when needed; chat replies in an `aria-live="polite"` region.
- Tested with VoiceOver (macOS/iOS) and TalkBack (Android) before each phase-7 PR.

Low-end devices
- Works on 3G and a 2 GB RAM Android: skeleton loaders, cached last-known AQI with its
  timestamp, no layout shift (CLS < 0.1), images/tiles lazy-loaded.

### 5.6 Problem relevance — Urban Air Quality

Personas every feature is checked against:
| Member | Why sensitive | Typical needs |
|---|---|---|
| Child (school-age) | Higher breathing rate per kg | School/outdoor play decision, mask fit |
| Elder 60+ | Heart/lung risk | Walk timing, indoor tips |
| Person with asthma/COPD | Symptom triggers | Inhaler reminder, avoid peaks |
| Pregnant member | Sensitive group (WHO) | Lower exposure thresholds |
| Commuter / outdoor worker | Long outdoor time | Route, mask, best travel time |

Domain rules
- Show the **Indian AQI (CPCB NAQI)** by default, computed in code from pollutant
  concentrations; US AQI only as a secondary label. Categories: Good, Satisfactory,
  Moderately Polluted, Poor, Very Poor, Severe.
- Every AQI value shows **source + timestamp**; data > 2 h old is flagged stale.
- Advice is **actionable**: what to do, when, for whom ("Best walk window for member B: 3–5 pm").
- Every choice shows its impact: exposure avoided (µg·h) and/or CO₂ saved (kg), with an
  everyday equivalent. Emission factors are cited from ARAI / India GHG Platform / IPCC.
- Health answers: no diagnosis, trends only, plus "not medical advice — see a doctor if…".
- GRAP stage and winter context (stubble burning, inversions) explain *why today is bad*.

Feature gate (in every PR description):
> **Helps:** which persona · **Avoids:** what exposure/emission · **Evidence:** source used ·
> **Fallback:** what happens when data/LLM is missing

The `domain-reviewer` agent checks these.

---

## 6. Definition of Done

A feature is done when all of these are true:

- [ ] Acceptance criteria met and demonstrated in the running app
- [ ] Tests written; coverage thresholds hold; no network in unit tests
- [ ] `/check` green: format, lint, types, tests, audit, gitleaks, axe, bundle size
- [ ] `/review` findings fixed or explicitly deferred (with a reason in the PR)
- [ ] Fallback path exists and is tested (API down, LLM down, stale data)
- [ ] No hard-coded user-facing strings; en + hi keys both present
- [ ] Every number shown came from code; AQI has source + timestamp
- [ ] Security: no secrets, auth enforced, health data encrypted/anonymised as required
- [ ] Accessibility: keyboard + screen-reader pass, 320 px layout, contrast checked
- [ ] PR feature gate filled in (§5.6); `docs/PROGRESS.md` updated

---

## 7. Git & delivery

- `main` is always deployable. Work on `feat/<phase>-<slug>`, `fix/<slug>`, `chore/<slug>`.
- Conventional commits: `feat(tools): add OpenAQ client with cache`.
- One PR per feature even when solo. CI must pass before merge; squash-merge.
- CI (`.github/workflows/ci.yml`, created in Phase 0): ruff → mypy → pytest (+coverage) →
  pip-audit → gitleaks; eslint → tsc → vitest → build → bundle-size check; Playwright + axe
  from Phase 7.
- Releases: tag `v0.<phase>.0` when a phase completes.

---

## 8. Driving Claude Code (for a first-time user)

Daily rhythm
1. Open the project, run `/status` → Claude reads `PROGRESS.md` and proposes the next task.
2. `/feature <name>` → Claude frames it and enters plan mode. **Read the plan, push back, then approve.**
3. Let Claude write tests and code. Watch the diffs; ask "why?" whenever something is unclear.
4. `/check`, then `/review`. Fix findings.
5. Try the feature yourself in the browser.
6. Ask Claude to commit and open the PR. Then `/clear` before the next feature.

Slash commands
| Command | What it does |
|---|---|
| `/status` | Summarises progress and proposes the next step |
| `/feature <name>` | Runs the feature loop in §4 |
| `/check` | Runs every quality gate and reports pass/fail per factor |
| `/review` | Runs the 4 reviewer agents on the current diff in parallel and merges findings |

Agents (specialists Claude can call, or you can ask for by name)
| Agent | Looks for |
|---|---|
| `security-reviewer` | Secrets, auth/RLS, health-data routing, injection, CORS, deps |
| `a11y-reviewer` | WCAG 2.2 AA, colour-only info, keyboard, i18n, low-end device issues |
| `test-writer` | Missing edge cases and fallbacks; writes tests |
| `domain-reviewer` | Problem fit, CPCB correctness, provenance, health-safety wording |

Built-in tips
- **Plan mode** (Shift+Tab) for any change touching more than one file.
- `/clear` between features; `/compact` if a session gets long.
- `@path/to/file` in a message to point Claude at a file.
- Never paste API keys into chat. Use `scripts/check_env.py` to check config.
- Hooks auto-format your code after every edit, and Claude is blocked from touching `.env`.

---

## 9. Environment

- Python 3.12 managed by `uv` (`uv venv --python 3.12` in `backend/`); Node ≥ 20.
- `.env` in the repo root (backend); `frontend/.env.local` for `VITE_*` vars.
- New variable? Add it to `.env.example` (blank), `config.py`, and the Render/Vercel dashboards
  in the same PR.
- Ollama optional for local classification; the app must run without it.
