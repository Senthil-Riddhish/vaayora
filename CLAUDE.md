# CLAUDE.md — Vaayora

Platform name: **Vaayora** (Hindi: **वायोरा**). Use this name in all UI, page titles and docs.

GenAI assistant that helps families and communities navigate winter smog and urban air pollution.
It turns live + forecast air-quality data into a personal daily plan for each family member
(mask, school/office, best time outdoors, indoor tips, low-emission choices) and explains the
impact of every choice in plain terms: exposure avoided and emissions saved.

Full plan and reasoning: `docs/PLAN.md`. Read it when you need detail on a feature or data source.

**How we work: `docs/WORKFLOW.md` is the primary instruction document — read it first.**
No code or config changes until the user approves the plan in `docs/IMPLEMENTATION_PLAN.md`
and writes "PROCEED" (see WORKFLOW.md §0).

---

## Non-negotiable rules

1. **LLMs only plan and phrase. Code computes.** AQI values, exposure, risk scores, CO₂/PM saved,
   purifier timings come from Python code and APIs — never from an LLM. The LLM receives verified
   facts and explains them.
2. **At most 2 LLM calls per user query** (router + responder). Common intents ("AQI now?") are
   matched by keywords/embeddings and skip the LLM entirely.
3. **No paid endpoints.** Free tiers and local models only. Cerebras is excluded (no renewing free tier).
   Provider limits live in `backend/app/llm/providers.yaml`, never hard-coded — free tiers change often.
4. **Health data privacy:**
   - Health-related prompts go **only to Groq**, and only after `privacy.py` anonymises them
     (names → "member A", age → band like "60+", exact location → grid cell).
   - **Never** send health data to Gemini free tier (its free-tier data is used to improve Google's
     products) or OpenRouter.
   - If Groq is unavailable, health prompts fall back to **template answers** built from computed data.
5. **All persistent data lives in Supabase.** Render's filesystem is ephemeral — no local files,
   no SQLite in production.
6. **No diagnosis or clinical predictions.** Report exposure and symptom *trends* only. Every
   health-related answer carries a short "not medical advice — see a doctor if…" line.
   Symptom check-ins are **optional**; the app must work fully without them.
7. **Secrets only in `.env`.** Never commit it, never log or print keys, never echo them in errors.
8. Every AQI value shown carries its **source + timestamp**. Data older than 2 h is flagged as stale.
9. The app must keep working when **all** LLM providers are down (template answers).

---

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11+, FastAPI, Pydantic v2, httpx (async) |
| LLM gateway | Own small OpenAI-style client on httpx (no LiteLLM) + quota tracker, circuit breaker, privacy filter, routing rules |
| Database | PostgreSQL on Supabase (+ Supabase Auth, + pgvector for RAG) |
| Cache | Postgres cache table for MVP (AQI responses, LLM quota counters). Upstash Redis optional later |
| RAG embeddings | fastembed (small ONNX model, CPU, no key). Docs embedded once at ingest |
| Compute | Plain Python for the prototype; pandas, numpy, scikit-learn added with trends (phase 9) |
| Frontend | React + TypeScript (Vite), Tailwind CSS v4 (tokens in `src/styles/index.css`), Recharts, Leaflet + OpenStreetMap tiles |
| i18n | English + Hindi from day one (JSON message files) |
| Hosting | Backend → Render (free web service). Frontend → Vercel or Netlify (free) |
| Scheduled jobs | GitHub Actions cron (daily AQI snapshot; also keeps Supabase active) |
| Tests | pytest + respx (mock HTTP). Never hit live APIs in unit tests |
| Lint/format | ruff (Python), eslint + prettier (TS) |

---

## Repository layout

```
backend/
  app/
    main.py                 # FastAPI app factory: CORS, security headers, errors, routers
    config.py               # settings from env (pydantic-settings)
    api/                    # one router per resource (health, geo, aqi, me, members, plan, impact, chat)
    orchestrator/
      router.py             # intent classification -> JSON plan
      planner.py            # plan -> steps, parallel where independent
      executor.py           # runs tools / DB / compute
      validator.py          # freshness, units, ranges, fallbacks
      responder.py          # LLM phrasing from verified facts + RAG
      formatter.py          # text / table / chart-spec output
      templates.py          # no-LLM fallback answers
    llm/
      client.py             # one OpenAI-style chat call (Groq, Gemini, OpenRouter) over httpx
      gateway.py            # routing by task, fallback, ≤ 2 calls per message, health → Groq only
      providers.yaml        # models, roles, free-tier limits (config, not code)
      quota.py              # per-provider request/token counters
      circuit.py            # circuit breaker on 429/5xx
      privacy.py            # anonymise before any cloud call
    tools/
      openmeteo.py          # AQI forecast + weather (no key)
      openaq.py             # ground stations (key)
      waqi.py               # optional
      firms.py              # optional, stubble fires
      routing.py            # OSRM routes + exposure scoring
    compute/
      exposure.py           # dose = AQI x time outside x activity x protection
      risk.py               # per-member hourly risk (CPCB/WHO sensitive-group rules)
      impact.py             # CO2 / PM saved, everyday equivalents
      purifier.py           # CADR + room size -> time to clean
      trends.py             # optional check-ins -> personal triggers
    rag/
      ingest.py             # embed docs into pgvector
      retrieve.py
      sources/              # WHO AQG 2021, CPCB advisories, GRAP, mask/purifier guides
    db/
      models.py
      migrations/           # SQL migrations for Supabase
  tests/
  requirements.txt
frontend/
  src/
    pages/                  # Dashboard, Family, Chat, Insights, Settings
    components/             # AQICard, HourlyChart, ImpactCard, RouteMap, ...
    i18n/                   # en.json, hi.json
    lib/api.ts
docs/
  PLAN.md                   # exported idea/architecture doc
.github/workflows/
  daily_snapshot.yml
.env.example
```

---

## Orchestration pipeline

1. **Classify** — small model (Groq small or local Ollama) returns a JSON plan:
   ```json
   {
     "intent": "activity_timing",
     "entities": {"member": "member_b", "activity": "walk", "time_window": "evening"},
     "needs": ["forecast", "db_profile", "compute"],
     "format": "text+chart"
   }
   ```
   `needs` ⊆ `live_aqi | forecast | weather | db_profile | db_history | compute | route | rag | chart`.
   Validate the plan with Pydantic; on invalid JSON retry once, then use keyword fallback.
2. **Plan** — independent steps run in parallel (`asyncio.gather`).
3. **Execute** — tools, SQL, compute. No LLM.
4. **Validate** — stale data (>2 h) warned; missing station → fall back to Open-Meteo; unit and range checks.
5. **Generate** — responder LLM sees only verified facts + RAG snippets.
6. **Format** — text, table, or a chart spec built by code from the data (LLM never invents chart values).
7. **Return** to the web UI.

Example: "Can I take Dad for a walk this evening?" → `activity_timing` → profile (DB) + hourly
forecast (API) → risk per hour (code) → "Best window 3–5 pm; avoid after 7 pm" + hourly chart.

---

## LLM provider routing

| Task | Preferred order |
|---|---|
| Intent classification | local Ollama (dev) / Groq small model → keyword fallback |
| General chat, tool-using answers | Groq → Gemini → OpenRouter :free → template |
| Health-related (anonymised) | Groq → template. Never Gemini/OpenRouter |
| Long context, photo reports | Gemini → Groq |

- Model IDs change: copy exact IDs from the Groq / AI Studio consoles into `providers.yaml`.
- Groq limits apply **per organisation**, not per key. Gemini limits per project; daily quota
  resets at midnight Pacific (~13:30 IST). OpenRouter :free ≈ 20 req/min, 50 req/day.
- Quota tracker skips a provider *before* it hits its limit. Circuit breaker removes a provider
  for N minutes after repeated 429/5xx.

---

## Data sources

| Source | Use | Env var |
|---|---|---|
| Open-Meteo Air Quality + Weather | Live + 5-day hourly forecast, wind, boundary layer | none |
| OpenAQ v3 | Ground stations incl. CPCB | `OPENAQ_API_KEY` |
| WAQI / aqicn | Backup live AQI | `WAQI_TOKEN` (optional) |
| NASA FIRMS | Fire hotspots | `NASA_FIRMS_MAP_KEY` (optional) |
| data.gov.in (CPCB) | Official AQI, unreliable API | `DATA_GOV_IN_API_KEY` (optional) |
| OSM + OSRM public server | Routing (demo volume only) | none |
| Emission factors (ARAI / India GHG Platform / IPCC) | Impact cards | static file in `compute/` |

Cache AQI per location grid cell for 30–60 min in the Postgres cache table.

---

## Database (Supabase Postgres)

Tables: `families`, `members` (age_band, conditions[], commute_mode, devices), `env_snapshots`
(hourly AQI per grid cell), `exposure_log`, `checkins` (optional, symptom scores 0–3, inhaler use),
`actions` (low-emission actions + computed impact), `chat_messages` (today's chat only, encrypted,
deleted the next day),
`llm_usage` (provider, tokens, requests, day), `cache`, `rag_chunks` (pgvector).

- Health fields (`conditions`, `checkins.*`) are encrypted at application level with
  `HEALTH_DATA_ENCRYPTION_KEY` and stored apart from names.
- Row Level Security on: users only see their own family.
- DPDP Act 2023: explicit consent screen, `DELETE /me` endpoint that wipes all user data,
  collect only what features need.

---

## Free-tier gotchas

- **Supabase** pauses a free project after ~1 week of low DB activity → the daily GitHub Actions
  snapshot job keeps it active. Max 2 active free projects; use one.
- **Render** free web service sleeps after 15 min idle; first request takes ~1 min. Filesystem is
  wiped on restart/redeploy. Expose a light `GET /health` (no DB) for warm-up pings.
- **Ollama** is for local dev/classification only — free hosting has no GPU.

---

## Commands

```bash
# backend (Python 3.12 via uv)
cd backend && uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
pytest -q   # DB tests need TEST_DATABASE_URL (disposable Postgres, e.g. docker postgres:17)
python -m app.db.migrate --dry-run   # list pending SQL migrations; drop --dry-run to apply
ruff check . && ruff format .

# frontend
cd frontend && npm install
npm run dev          # http://localhost:5173
npm run build
npm run gen:api      # regenerate src/lib/api-types.ts from the backend schema
```

`.env` lives in the repo root (backend reads it); frontend vars go in `frontend/.env.local`
with the `VITE_` prefix. Only the Supabase **anon** key may ever reach the frontend.

---

## Conventions

- Type hints everywhere; Pydantic models for every API request/response and LLM JSON plan.
- Every external call: timeout, retry with backoff, and a typed error → fallback path.
- Every tool/compute function has a unit test with mocked HTTP.
- Units explicit in names (`pm25_ugm3`, `minutes_outdoors`, `co2_kg`).
- Keep the LLM prompts in `backend/app/orchestrator/prompts/` as files, not inline strings.
- UI copy goes through i18n files — no hard-coded user-facing strings.

---

## Build order (MVP)

1. Scaffold backend + frontend; `GET /health`; CORS; env loading.
2. Tools: Open-Meteo + OpenAQ with cache table and tests.
3. Supabase schema + migrations, auth, family/member CRUD, consent + delete endpoint.
4. Compute: hourly risk per member, exposure, impact cards, purifier timing.
5. LLM gateway: Groq + Ollama + Gemini, quota tracker, circuit breaker, privacy filter, templates.
6. Orchestrator + `POST /chat`.
7. Frontend: dashboard (AQI + forecast chart), family profiles, daily plan per member, chat,
   impact cards. English + Hindi.
8. RAG ingest of WHO / CPCB / GRAP / mask & purifier guides.
9. Optional check-ins + personal trends.
10. Deploy (Render + Vercel) and GitHub Actions daily snapshot.

Stretch: cleanest-exposure route, ventilation window, GRAP stage card, emergency SOS demo
(family/caregiver alert, 112 / 108 info), community dashboard, citizen reporting, WhatsApp bot,
stubble-fire "why today" map.
