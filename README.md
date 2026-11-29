# Vaayora (वायोरा)

Vaayora helps families in Indian cities get through smog season. It turns live and forecast
air-quality data into a daily plan for each family member: whether to go out and when, which
mask, what to do at home, and a lower-emission way to travel. Every choice is explained in
plain terms. It works in English and Hindi.

- **Public:** current AQI with source and time, a 72-hour forecast (chart and table),
  pollutants, weather, advice for the day, a purifier calculator, and chat.
- **Signed in:** family profiles, a plan for each person, the impact of low-emission choices,
  and today's chat history.

Product plan: [`docs/PLAN.md`](docs/PLAN.md) · Build plan:
[`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) · How we work:
[`docs/WORKFLOW.md`](docs/WORKFLOW.md) · Progress: [`docs/PROGRESS.md`](docs/PROGRESS.md)

## How it works

```
Browser (React)  ──►  FastAPI backend  ──►  Open-Meteo (AQI + weather, no key)
     │                      │          ──►  OpenAQ (ground stations)
     │                      │          ──►  Open-Meteo geocoding + OSM Nominatim (place names)
     │                      │          ──►  Groq → Gemini → OpenRouter (chat wording only)
     ▼                      ▼
Supabase Auth        Supabase Postgres (family, encrypted health fields, cache,
(sign-in only)       chat for today, AI usage counters)
```

Four rules shape the code:

1. **Code computes, the AI only words the answer.** AQI, risk, exposure, impact and purifier
   times come from Python in `backend/app/compute/`. Every decision in a family plan comes from
   code; the optional AI explanations on the plan page only put those decisions into words.
2. **At most 2 AI calls per chat message**; common questions use none. When every AI provider
   is down, chat answers from fixed templates.
3. **Health data goes to Groq only**, after names, ages and locations are anonymised. It is
   never sent to Gemini or OpenRouter. Health fields are encrypted in the database.
4. **Every AQI shows its source and time**; data older than 2 hours is marked as stale.

## Setup

Needs Python 3.12 (via [uv](https://docs.astral.sh/uv/)), Node 22.22+ and a free Supabase project.

```bash
# 1. Keys: copy the example and fill it in (never commit the real file)
cp .env.example .env
python3 scripts/check_env.py        # lists which keys are set, never their values

# 2. Backend
cd backend
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt -r requirements-dev.txt
python -m app.db.migrate --dry-run  # list pending database migrations
python -m app.db.migrate            # apply them
uvicorn app.main:app --reload --port 8000

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

Frontend settings go in `frontend/.env.local`:

| Name | What |
|---|---|
| `VITE_API_BASE_URL` | Backend address, e.g. `http://localhost:8000` |
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Supabase **anon** (publishable) key. No other key may reach the browser |
| `VITE_PRIVACY_CONTACT_EMAIL` | Optional. Shown as "Questions about your data" in the consent notice and Settings |

Supabase settings: Authentication → minimum password length 8, leaked-password protection,
"Secure password change" and "Secure email change"; URL Configuration → exact redirect URLs only.

## Tests and checks

```bash
# backend
cd backend
pytest -q                 # database tests need TEST_DATABASE_URL (a throwaway Postgres)
ruff check . && ruff format --check .
mypy --strict app/
pip-audit -r requirements.txt

# frontend
cd frontend
npm run lint && npm run typecheck
npm test -- --run         # unit tests, including axe accessibility checks
npm run build
npm run check:bundle      # no secret keys in the built files
npm run check:size        # first download stays within 200 KiB gzip
npm run e2e               # Playwright journeys, English and Hindi, desktop and 320 px phone
npm run gen:api           # regenerate API types after a backend change
```

Unit tests never call real services: HTTP is mocked with respx (backend) and MSW (frontend).
The Playwright journeys fake both Supabase and the API, so they need no accounts. CI runs all
of the above, plus a gitleaks secret scan, on every pull request.

## API

| Route | What |
|---|---|
| `GET /health` | Light check, no database (used to wake the server) |
| `GET /geo/search`, `GET /geo/reverse` | Place search and "near you" names |
| `GET /aqi/current`, `GET /aqi/forecast` | AQI now and the hourly forecast for a grid cell |
| `GET /aqi/map` | The air around a place: 5 × 5 squares of ~11 km, next 72 h, wind, nearby monitors |
| `GET /me`, `PUT /me/consent`, `PUT /me/settings`, `DELETE /me` | Account, consent, settings, delete everything (asks for the password again) |
| `GET/POST /members`, `GET/PATCH/DELETE /members/{id}` | Family members |
| `GET /plans`, `GET /plans/{member_id}` | Daily plans, today or tomorrow (the full plan adds the usual day, 5-day outlook and hourly risk) |
| `GET /plans/{member_id}/story` | AI-written explanations of one plan (Groq only, anonymised, checked, saved for the day) |
| `GET /impact/options`, `POST /impact/actions`, `GET /impact/summary`, `GET /purifier` | Low-emission options, savings, purifier time |
| `POST /chat`, `GET/DELETE /chat/history` | Chat and today's history |

The full schema is at `http://localhost:8000/docs` when `APP_ENV=development`.

## Repository

```
backend/app/
  api/            one router per resource
  compute/        AQI (CPCB), risk, exposure, daily plan, impact, purifier
  tools/          Open-Meteo, OpenAQ, geocoding clients
  llm/            AI gateway: providers.yaml, quota, circuit breaker, privacy filter
  orchestrator/   chat: intent → tools → checks → wording → templates
  db/             asyncpg access + SQL migrations
frontend/src/
  pages/          Dashboard, Family, MemberPlan, Chat, Impact, Settings, Onboarding, Login
  components/     air, plan, family, chat, layout, ui
  i18n/           en.json, hi.json
frontend/e2e/     Playwright journeys
docs/             plans, workflow, progress
```

## Privacy

- Health conditions are optional, need explicit consent, and are encrypted in the app before
  they are stored.
- Locations are kept as an area of about 11 km. Exact coordinates are never stored, logged or
  sent to outside services.
- Chat history keeps today's messages only (encrypted); older messages are deleted (within 48 h
  at the latest).
- `DELETE /me` (Settings → Delete my account) removes all of a user's data. It asks for the
  password again; that guards against a device left signed in, but someone who can use that
  session to change the password could still get past it, so keep "Secure password change" on.
- Vaayora gives general guidance, not medical advice. Every plan and every health-related
  answer says so.

## Free tiers

Everything runs on free tiers: Supabase, Groq, Gemini, OpenRouter `:free` models, Open-Meteo,
OpenAQ and OpenStreetMap. AI limits live in `backend/app/llm/providers.yaml`; the app stops
using a provider just before its limit and falls back to the next one, then to templates.
