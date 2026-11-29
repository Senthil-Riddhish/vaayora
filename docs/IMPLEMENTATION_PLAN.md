# IMPLEMENTATION_PLAN.md — Working Prototype

**Status: DRAFT — awaiting approval.** No code is written until the user writes "PROCEED"
(`docs/WORKFLOW.md` §0). Product rules: `CLAUDE.md`. Quality gates: `docs/WORKFLOW.md` §5.

---

## 1. Scope

### Agreed decisions (from clarification, 2026-11-26)

| Topic | Decision |
|---|---|
| Prototype scope | **Core demo**: live + forecast AQI dashboard, family members, per-member daily plan, chat (LLM + template fallback), impact cards |
| Auth | Supabase email login; family data per user; consent screen before health fields |
| Location | Browser GPS; if denied → city search (Open-Meteo geocoding); default Delhi NCR |
| Design | `frontend/DESIGN-airbnb.md` **exactly as written**, including Rausch `#ff385c` accent |
| Layout priority | **Desktop-first**, responsive down to mobile with the design's breakpoints |
| Chat | Own page, full reply with a typing indicator (no streaming) |
| Language | **English is the default.** A language selector in the top bar switches to **Hindi**; then *all* UI text **and chat replies** are in Hindi. Choice is remembered |
| Workflow | Approval rules in `docs/WORKFLOW.md` §0 |
| Platform name | **Vaayora** (Hindi: वायोरा) — top bar, page titles, emails, docs |
| Logo | `frontend/LogoImage.png` (886 × 886, transparent): teal leaf/air mark stacked above the "Vaayora" wordmark. Original kept untouched; in P1 I make trimmed copies in `frontend/public/brand/`: **mark only** (top bar, next to "Vaayora" text, and favicon) and **full stacked logo** (Landing hero, Login card) |
| Accent | Rausch `#ff385c` as designed; teal appears only in the logo |
| Tooling | Claude installs `uv`, `gitleaks`, `pre-commit` via Homebrew; Python 3.12 via `uv` (system Python untouched) |
| Git | `git init` + private GitHub repo via `gh`; one branch + PR per phase; Claude commits at phase end after your OK |
| Sign-up email | Confirmation **off** during development (you toggle it in Supabase); back **on** before going live |

### In the prototype
Dashboard · Family profiles · Daily plan per member · Chat · Impact cards · Login + consent +
onboarding · Settings (location, delete account) · `DELETE /me` · English/Hindi language switch.

### Language behaviour
- Default language is **English** for every new visitor.
- The **language selector** (`English | हिन्दी`) sits in the top bar on every page, including Login.
- Selecting Hindi switches **everything**: nav, pages, buttons, forms, errors, AQI categories,
  daily plans, impact cards, disclaimers, and **chat replies** (LLM and template answers).
- Switching back to English restores English everywhere, instantly, without reloading.
- The choice is saved in the browser (before login) and in the user's profile (after login).
- Numbers stay in standard digits (e.g. "AQI 312"); units are translated ("µg/m³" stays, labels change).
- Chat accepts questions typed in English, Hindi or Hinglish; the **reply language follows the
  selector**, not the language of the question.

### Not in the prototype (later phases, unchanged from CLAUDE.md)
RAG · symptom check-ins & trends · purifier timing · cleanest route / map ·
GRAP card · SOS · deployment to Render/Vercel and the daily snapshot job · Ollama.

---

## 2. Architecture

```
┌──────────────────────── Browser (React SPA, Vite) ───────────────────────┐
│ Pages ─ components ─ React Query cache ─ lib/api.ts ─ lib/supabase.ts    │
└──────────┬─────────────────────────────────────────────┬─────────────────┘
           │ 1. sign in (email)                          │ 2. REST + JSON
           ▼                                             │    Authorization: Bearer <JWT>
   ┌──────────────┐                                      ▼
   │ Supabase Auth│◄─── JWKS (verify JWT) ──── ┌───────────────────────────┐
   └──────────────┘                            │  FastAPI backend          │
                                               │  api/ routers             │
                                               │   ├─ orchestrator/ (chat) │
                                               │   ├─ compute/  (pure)     │
                                               │   ├─ tools/    (HTTP I/O) │──► Open-Meteo AQ + weather + geocoding
                                               │   ├─ llm/      (gateway)  │──► OpenAQ v3
                                               │   └─ db/       (asyncpg)  │──► Groq → Gemini → OpenRouter → template
                                               └────────────┬──────────────┘
                                                            ▼
                                               Supabase Postgres (session pooler)
```

How the two sides interact
- The frontend talks to Supabase **only for authentication** (sign up, sign in, session refresh).
  It never reads or writes app tables directly.
- Every data request goes to FastAPI with the Supabase access token. The backend verifies it
  against Supabase's JWKS and takes `user_id` from the token.
- The backend connects to Postgres with `DATABASE_URL`. That role **bypasses RLS**, so every
  query is scoped by `family_id` derived from the token in the repository layer. RLS is still
  enabled on all tables as defence-in-depth (it blocks any direct anon-key access).
- All numbers (AQI, risk, exposure, impact) are computed in `compute/`; the LLM only phrases.

---

## 3. File structure

Estimated **~105 new files** (≈ 50 backend incl. tests, ≈ 45 frontend incl. tests, ≈ 10 root/tooling).
Existing files are kept as they are; only the ones marked *modify* change.

### 3.1 Root / tooling (~10)
| File | Purpose |
|---|---|
| `.claude/hooks/format_on_save.py` | *new* — ruff/prettier after edits (fixes the current hook error) |
| `.claude/hooks/protect_secrets.py` | *modify* — only block commands that read/write `.env`, not ones that merely mention it |
| `scripts/check_env.py` | *new* — shows which env vars are set (names only) |
| `scripts/migrate.py` | *new* — applies SQL migrations in order, tracks them in `schema_migrations` |
| `.pre-commit-config.yaml` | *new* — ruff, prettier, gitleaks |
| `.github/workflows/ci.yml` | *new* — lint, types, tests, audit for both sides |
| `CLAUDE.md` | *modify* — Hindi "later", routers in `app/api/`, pandas deferred (see §10) |
| `docs/PROGRESS.md` | *modify* — tick items as phases finish |

### 3.2 Backend (`backend/`, ~50)
| Path | Purpose |
|---|---|
| `pyproject.toml`, `requirements.txt`, `requirements-dev.txt` | deps, ruff/mypy/pytest config |
| `app/main.py` | app factory, CORS, security headers, router registration, lifespan (DB pool, HTTP client) |
| `app/config.py` | pydantic-settings, reads root `.env` |
| `app/deps.py` | dependencies: current user (JWT), DB connection, settings |
| `app/logging.py` | structured logs with secret/PII redaction |
| `app/errors.py` | typed errors → `{error: {code, message}}` responses |
| `app/auth.py` | Supabase JWT verification via JWKS (cached) |
| `app/api/health.py` | `GET /health` |
| `app/api/geo.py` | location search |
| `app/api/aqi.py` | current + forecast AQI |
| `app/api/me.py` | profile, settings, consent, `DELETE /me` |
| `app/api/members.py` | family member CRUD |
| `app/api/plan.py` | daily plans |
| `app/api/impact.py` | impact options + log chosen action |
| `app/api/chat.py` | `POST /chat` |
| `app/schemas/{common,aqi,geo,me,members,plan,impact,chat}.py` | Pydantic request/response models |
| `app/tools/http.py` | shared `httpx.AsyncClient`, timeouts, retry/backoff, `ToolError` |
| `app/tools/openmeteo.py` | AQ forecast (PM2.5, PM10, NO₂, SO₂, CO, O₃) + weather (wind, BLH, temp) |
| `app/tools/geocode.py` | Open-Meteo geocoding (city search) |
| `app/tools/openaq.py` | nearest ground station latest values |
| `app/compute/aqi_india.py` | CPCB NAQI sub-indices + overall AQI + category |
| `app/compute/grid.py` | lat/lon → ~0.1° grid cell (privacy + cache key) |
| `app/compute/risk.py` | hourly risk per member (age band, conditions, activity) |
| `app/compute/exposure.py` | dose = concentration × minutes × activity × mask factor |
| `app/compute/daily_plan.py` | mask, school/office, best outdoor window, indoor tips, low-emission tip |
| `app/compute/impact.py` + `emission_factors.yaml` | CO₂/PM saved, exposure avoided, everyday equivalents (cited) |
| `app/llm/providers.yaml` | models, roles, free-tier limits |
| `app/llm/gateway.py` | Routing by task, fallback chain (own httpx client in `llm/client.py`; no LiteLLM) |
| `app/llm/quota.py`, `app/llm/circuit.py` | per-provider counters (`llm_usage`), circuit breaker |
| `app/llm/privacy.py` | anonymise names / age / location before any cloud call |
| `app/orchestrator/keywords.py` | fast-path intent matching (0 LLM calls) |
| `app/orchestrator/router.py` | LLM intent → validated `IntentPlan` |
| `app/orchestrator/planner.py`, `executor.py` | run needed tools/compute in parallel |
| `app/orchestrator/validator.py` | stale (> 2 h), ranges, fallbacks |
| `app/orchestrator/responder.py` | LLM phrasing from verified facts |
| `app/orchestrator/formatter.py` | text + chart spec built from data |
| `app/orchestrator/templates.py` | no-LLM answers |
| `app/orchestrator/prompts/router.md`, `responder.md`, `responder_health.md` | prompt files |
| `app/db/pool.py` | asyncpg pool |
| `app/db/crypto.py` | Fernet encrypt/decrypt for health fields |
| `app/db/repos/{profiles,members,cache,usage,actions}.py` | SQL per table, always scoped by family |
| `app/db/migrations/0001_init.sql`, `0002_rls.sql` | schema + RLS policies |
| `tests/...` (~18 files) | mirrors `app/`; `fixtures/` JSON for each API |

### 3.3 Frontend (`frontend/`, ~45)
| Path | Purpose |
|---|---|
| `package.json`, `vite.config.ts`, `tsconfig.json`, `tailwind.config.ts`, `eslint`/`prettier` config, `index.html` | tooling |
| `src/main.tsx`, `src/App.tsx`, `src/routes.tsx` | entry, providers, routes (lazy pages) |
| `src/styles/tokens.css` | CSS variables generated from `DESIGN-airbnb.md` (colors, type, radii, spacing, shadow) |
| `src/i18n/index.ts`, `src/i18n/en.json`, `src/i18n/hi.json` | i18next setup, all UI copy in both languages; sets `<html lang>`; English fallback for any missing key |
| `src/lib/language.tsx` | language context: read/save choice (localStorage + profile), expose `language` to API calls |
| `src/lib/api.ts` | the only `fetch` wrapper: base URL, token, errors |
| `src/lib/api-types.ts` | generated from backend OpenAPI |
| `src/lib/supabase.ts`, `src/lib/auth.tsx` | Supabase client (anon key), session context, `RequireAuth` |
| `src/lib/location.ts` | GPS → fallback search → stored preference |
| `src/hooks/` (`useAqi`, `useForecast`, `useMembers`, `usePlans`, `useImpact`, `useChat`) | React Query hooks |
| `src/pages/` (8) | see §4 |
| `src/components/` (~20) | see §5 |
| `src/test/` + `*.test.tsx` (~10) | Vitest + Testing Library + MSW + vitest-axe |

---

## 4. Pages & navigation

Detailed screen sketches for every page: **`docs/FRONTEND_PLAN.md`**.

Desktop top nav (80 px, design `top-nav`): logo left · tabs centre **Dashboard · Family · Chat ·
Impact** (active tab = 2 px ink underline) · location pill + **language selector
(`English | हिन्दी`)** + account menu right (Settings, Sign out). Below 744 px: logo + language
selector + hamburger sheet. The Login page shows the same top bar with the language selector.

### Access model (updated 2026-11-27): public air data, family behind login

Air quality is public information, so the site is open to everyone; only family and personal
data needs a login. All four sections are visible in the top bar for everyone. A locked section
shows a `SignInPrompt` card (lock icon, one sentence, Rausch **Sign in** button that returns to
the same page) instead of redirecting.

| Route | Page | Signed out (guest) | Signed in (adds) |
|---|---|---|---|
| `/` | **Dashboard (home)** | Welcome strip (what Vaayora does + Sign in), Where·When search pill, AQI hero card, today's general advice, 72 h forecast chart + table, pollutants, weather | Greeting, saved home location, "Who" segment, family plan cards, impact teaser; welcome strip hidden |
| `/dashboard` | — | redirects to `/` | redirects to `/` |
| `/login` | Login | Email + password sign-in / sign-up, reset link | (redirects to `/`) |
| `/reset-password` | Reset password | from the reset email | |
| `/onboarding` | Onboarding | `SignInPrompt` | Optional: step 1 consent (DPDP) → step 2 home area → step 3 add member(s); "Do this later" returns home |
| `/family` | Family | `SignInPrompt` | Member cards, add/edit/delete member |
| `/family/:memberId` | Member plan | `SignInPrompt` | Full daily plan + hourly risk chart for one member |
| `/chat` | Chat | General air questions only (~10 messages/hour per IP); family questions get a sign-in reply built by code, no LLM call | Personal questions about the family |
| `/impact` | Impact | `SignInPrompt` (public calculator may come in P4) | Low-emission choices with exposure avoided / CO₂ saved; mark as done |
| `/settings` | Settings | Language only + Sign in | Home location, language, privacy & consent, delete account |
| `*` | Not found | Link back home | |

Guest location (search or GPS) is kept **only in the browser** (localStorage), never on the server.
Default for a first visit: **Delhi**, shown immediately; GPS permission is asked only when the user
taps "Use my location".

**Chat access is enforced by code, not by the AI**: the backend checks the login token first; a
guest request never loads family data, so the LLM cannot reveal it (see §9).

Flow: `/` Dashboard (public) → Sign in → `/` with a "Set up your family" card (until consent +
home area + ≥ 1 member exist) → `/onboarding` when the user chooses (decision 2026-11-27: optional).

---

## 5. UI panels & components

| Component | Where | Responsibility |
|---|---|---|
| `TopNav`, `MobileNavSheet`, `AccountMenu` | all | navigation per design |
| `LanguageSelector` | top bar (all pages), settings | `English | हिन्दी` toggle; keyboard accessible; labelled in both scripts; updates UI instantly and saves choice |
| `LocationSearchPill` | nav, dashboard, onboarding | GPS button + city search (design `search-bar-pill` + `search-orb`) |
| `AqiHeroCard` | dashboard | Indian AQI number (design `rating-display` 64 px), category word + icon, source + timestamp, stale badge |
| `PollutantGrid` | dashboard | PM2.5, PM10, NO₂, SO₂, CO, O₃ with units and dominant pollutant |
| `WeatherStrip` | dashboard | wind, temperature, boundary-layer height (explains "why today") |
| `HourlyForecastChart` + `ChartTableToggle` | dashboard, member plan | Recharts bars coloured by AQI category, with table view and text summary |
| `MemberPlanCard` | dashboard, family | per member: mask, go/avoid outdoors, best window, top tip |
| `MemberCard`, `MemberForm` (modal) | family, onboarding | name/nickname, age band, conditions (consent-gated), commute mode, outdoor minutes, mask type |
| `DailyPlanDetail` | member plan | all plan sections + reasons + "not medical advice" line |
| `ImpactCard`, `ImpactSummary` | impact | choice, exposure avoided (µg·h), CO₂ saved (kg), everyday equivalent, source; "I did this" |
| `ChatThread`, `ChatMessage`, `ChatComposer`, `SuggestedQuestions`, `TypingIndicator` | chat | messages in `aria-live` region; assistant messages show sources/timestamp and optional chart |
| `ConsentPanel` | onboarding, settings | purpose, what is stored, accept / withdraw |
| `DeleteAccountDialog` | settings | confirm → `DELETE /me` → sign out |
| `Button`, `IconButton`, `TextInput`, `Select`, `Modal`, `Badge`, `Card`, `Skeleton`, `ErrorState`, `EmptyState` | shared | design primitives from `DESIGN-airbnb.md` |

AQI category colours (CPCB standard) are used only for AQI data; the design accent is used for CTAs.

---

## 6. Backend: services & API endpoints

All responses are Pydantic models; errors use `{error: {code, message}}`. **Public** routes:
`/health`, `/geo/search`, `/aqi/current`, `/aqi/forecast`, and `/chat` in guest mode. They carry
no personal data, have a per-IP rate limit and are cached per grid cell. **Every other route
requires a valid Supabase JWT** (verification added in P3 with the first family endpoints).

| Method & path | Request | Response | Notes |
|---|---|---|---|
| `GET /health` | — | `{status}` | no DB, < 100 ms |
| `GET /geo/search?q=` | city text | `[{name, admin, lat, lon}]` | Open-Meteo geocoding, cached 24 h |
| `GET /aqi/current?lat&lon` | coords | `AqiReading` | Indian AQI + category + pollutants + `source`, `observed_at`, `is_stale`; OpenAQ station if within ~10 km, else Open-Meteo |
| `GET /aqi/forecast?lat&lon&hours=72` | coords | `[HourlyAqi]` + weather | Open-Meteo, cached 30–60 min per grid cell |
| `GET /me` | — | profile, settings, consent status, onboarding status | |
| `PUT /me/settings` | location, language | profile | location stored as grid cell + label |
| `PUT /me/consent` | `{health}` | profile | records consent at the current version; `health: false` deletes all health fields (withdrawing everything = `DELETE /me`) |
| `DELETE /me` | — | 204 | wipes all user rows + Supabase auth user |
| `GET /members` · `POST /members` · `PATCH /members/{id}` · `DELETE /members/{id}` | member fields | `Member` | conditions only accepted with consent; encrypted at rest |
| `GET /plans/today` | — | `[MemberPlan]` | uses home location + forecast + compute |
| `GET /plans/{member_id}` | `date?` | `MemberPlan` + hourly risk | |
| `GET /impact/options` | `member_id?` | `[ImpactOption]` | computed from commute mode, distances, factors |
| `POST /impact/actions` | option id | `ActionLog` | stores chosen action + computed savings |
| `POST /chat` | `{message, history[≤4], language: "en"/"hi", lat?, lon?}` | `{reply, facts, chart?, sources, disclaimer?, mode: "fast"/"llm"/"template", language}` | JWT optional. Guest: general air intents only, ~10/hour per IP, family intents → code-built sign-in reply (no LLM). Signed in: rate-limited per user, family facts loaded. `reply` and `disclaimer` in the requested language |

Language in the API
- Structured endpoints (`/aqi`, `/plans`, `/impact`) return **codes + numbers**, not sentences
  (e.g. `{"mask": "n95", "reason": "pm25_very_poor", "best_window": {"start": "15:00", "end": "17:00"}}`).
  The frontend turns codes into English or Hindi text via i18n, so switching language needs no
  new API call.
- Only `/chat` returns prose; it takes `language` and answers in that language.

Business logic placement
- **tools/** fetch and normalise raw data (no decisions).
- **compute/** turns data + profile into AQI, risk, exposure, plans, impact (pure, ≥ 95 % tested).
- **api/** validates input, loads profile, calls compute/tools, returns models.
- **orchestrator/** is used only by `/chat`.

---

## 7. API integration (frontend ↔ backend)

- `lib/api.ts`: base URL from `VITE_API_BASE_URL`; attaches the Supabase access token; parses the
  error envelope into a typed `ApiError`; 15 s timeout; one retry on network failure for GETs.
- Types: `npm run gen:api` runs `openapi-typescript` against `http://localhost:8000/openapi.json`.
- Server state via **React Query**: AQI `staleTime` 10 min, forecast 30 min, members/plans until
  mutated (mutations invalidate `members` and `plans`).
- 401 → refresh session once → else redirect to `/login`.
- Every request sends `Accept-Language: en|hi`; `/chat` also sends `language` in the body.
  Backend error messages are returned as codes and translated by the frontend.
- Loading = skeletons; errors = `ErrorState` with retry; stale data shown with its timestamp and a
  "stale" badge instead of disappearing.
- Location: GPS coords are sent only to the backend, which rounds them to a grid cell before
  storing or caching.

Example flow — Dashboard load:
`GET /me` → home grid cell → in parallel `GET /aqi/current`, `GET /aqi/forecast`, `GET /plans/today`
→ backend: cache hit? return : fetch Open-Meteo (+ OpenAQ) concurrently → compute AQI/risk/plans →
cache → respond.

---

## 8. Database & data flow

Supabase Postgres, migrations in `backend/app/db/migrations/`, applied with `scripts/migrate.py`.

| Table | Key columns | Notes |
|---|---|---|
| `profiles` | `user_id` (PK, = auth user), `home_label`, `home_grid_cell`, `language`, `consent_version`, `consent_at` | one per user |
| `families` | `id`, `owner_user_id` | one family per user in the prototype |
| `members` | `id`, `family_id`, `nickname`, `age_band`, `commute_mode`, `outdoor_minutes`, `mask_type` | no health data here |
| `member_health` | `member_id` (PK), `conditions_enc` (bytea) | Fernet-encrypted, stored apart from names |
| `env_snapshots` | `grid_cell`, `hour`, pollutants, `aqi_in`, `source` | written on fetch; unique (`grid_cell`, `hour`) |
| `cache` | `key` (PK), `value` jsonb, `expires_at` | API response cache |
| `actions` | `id`, `family_id`, `member_id`, `kind`, `co2_kg`, `exposure_avoided_ugh`, `created_at` | impact log |
| `llm_usage` | `provider`, `day`, `requests`, `tokens` | quota tracker |
| `schema_migrations` | `version`, `applied_at` | migration tracking |

Deferred tables (later phases): `exposure_log`, `checkins`, `rag_chunks`. Chat: `chat_messages`
(today only, encrypted; §11d).

RLS enabled on every table; policies allow a user only rows where `family_id` / `user_id` is theirs.
Indexes on all FKs and `env_snapshots(grid_cell, hour)`, `cache(expires_at)`.

Module interactions: `api` → `db/repos` (scoped by family) and `compute`; `compute` never touches
the DB; health fields are decrypted only inside the request that needs them.

---

## 9. AI integration

```
message ─► keywords.py ──match──► executor ─► templates/formatter ─► reply   (0 LLM calls)
              │ no match
              ▼
          router (Groq small, JSON) ─► IntentPlan (Pydantic, enum intents/needs)
              │ invalid → retry once → keyword fallback
              ▼
          planner/executor (tools + compute in parallel) ─► validator
              ▼
          is_health?  ── yes ─► privacy.py ─► Groq ─► (down) template
                      ── no  ─► Groq ─► Gemini ─► OpenRouter :free ─► template
              ▼
          formatter: reply + chart spec from data + sources + disclaimer
```

- **Max 2 LLM calls** (router + responder); enforced by a call counter in tests.
- **Intents** (prototype): `aqi_now`, `forecast`, `activity_timing`, `mask_advice`,
  `school_office`, `indoor_tips`, `impact_choice`, `health_concern`, `explain_why`, `general`.
- **Health detection**: intent `health_concern`, a member with stored conditions referenced, or
  health keywords → health path (Groq or template only).
- **Privacy**: names → "member A", ages → bands, coordinates → grid cell, before any cloud call.
- **Prompts** in `orchestrator/prompts/*.md`; responder receives only verified facts
  (JSON) + user question; told to use only those facts and never invent numbers.
- **Models** come from `providers.yaml` (exact IDs copied from the Groq / AI Studio consoles at
  implementation time). Proposed roles: Groq small model for routing, Groq large model for
  answers, Gemini Flash as non-health backup, one OpenRouter `:free` model as last resort.
- **Language**: the router always works in English internally (its JSON plan is
  language-neutral); the responder prompt is told to answer in the selected language using
  simple everyday Hindi (Devanagari) when `language = "hi"`. Template answers and the
  "not medical advice" line exist in both languages. Keyword fast path matches English, Hindi
  and Hinglish terms (e.g. "AQI kitna hai", "हवा कैसी है"). No extra LLM call is used for translation.
- **History**: the client sends the last ≤ 4 turns (anonymised server-side); signed-in users'
  chat for the current day is saved encrypted and deleted the next day (§11d), never sent to an AI
  beyond those 4 turns; previously: no server-side chat
  memory in the prototype (summaries would need a 3rd LLM call).
- **All providers down** → template answer built from the same facts (tested).

---

## 10. Dependencies & configuration

Backend (Python 3.12 via `uv`)
- Runtime: `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `httpx`,
  `asyncpg`, `pyyaml`, `tzdata`, `cryptography`, `pyjwt[crypto]`. Retry/backoff
  (`tools/base.py`) and the rate limiter (`ratelimit.py`) are small in-house helpers instead of
  `tenacity`/`slowapi` (decided in P2: fewer deps, easier to test)
- Dev: `pytest`, `pytest-asyncio`, `pytest-cov`, `respx`, `ruff`, `mypy`, `pip-audit`, `pre-commit`
- Deferred: `pandas`, `numpy`, `scikit-learn`, `fastembed` (not needed until trends/RAG)

Frontend (Node ≥ 20)
- Runtime: `react`, `react-dom`, `react-router-dom`, `@supabase/supabase-js`,
  `@tanstack/react-query`, `recharts`, `i18next`, `react-i18next`, `lucide-react` (icons),
  `@fontsource-variable/inter` (design's stated substitute for Airbnb Cereal),
  `@fontsource-variable/noto-sans-devanagari` (Hindi text; loaded only when Hindi is selected)
- Dev: `vite`, `typescript`, `tailwindcss`, `eslint` (+ `jsx-a11y`, `react-hooks`), `prettier`,
  `vitest`, `@testing-library/react`, `@testing-library/user-event`, `msw`, `vitest-axe`,
  `openapi-typescript`, `@playwright/test`

Environment
- Root `.env` (already filled): no new variables needed except **`HEALTH_DATA_ENCRYPTION_KEY`**
  (you generate it after the backend venv exists). The Supabase JWKS URL is derived from `SUPABASE_URL`.
- `frontend/.env.local` (to create): `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.

External configuration (you do these in dashboards; I'll give exact steps)
- Supabase → Authentication → URL configuration: Site URL `http://localhost:5173`.
- Supabase → Authentication → Email: for development, consider turning **off** email
  confirmation (the built-in email sender has a very low hourly limit).
- Groq / AI Studio: copy exact model IDs for `providers.yaml`.

CLAUDE.md updates needed (documentation only, on approval)
- Routes live in `app/api/` routers instead of `main.py`.
- pandas/numpy/scikit-learn deferred until trends.

---

## 11. Implementation phases & milestones

Each phase: tests first → build → `/check` → review → you verify → commit → tick `PROGRESS.md`.
I stop at the end of every phase for your OK before starting the next.

| Phase | Work | Milestone you can see |
|---|---|---|
| **P0 Tooling** | Fix the two hooks, `check_env.py`, `uv` + Python 3.12, `git init`, pre-commit, CI skeleton, generate encryption key (you run the command) | `python3 scripts/check_env.py` all green; first commit with hooks |
| **P1 Scaffold** | FastAPI app, config, `/health`, CORS, logging, errors. Vite + React + TS + Tailwind with design tokens, layout, `TopNav`, `LanguageSelector`, routing, i18n (en + hi), Supabase login page, `RequireAuth` | You can sign up / sign in, switch English ↔ हिन्दी, and see an empty dashboard in the design style |
| **P2 Air data + public site** | `tools/` (Open-Meteo, geocoding, OpenAQ), CPCB AQI compute, grid cells, cache table, `/geo`, `/aqi/*`. Public Dashboard as home with welcome strip, Where·When pill, `AqiHeroCard`, advice card, forecast chart + table, `PollutantGrid`, `WeatherStrip`; `SignInPrompt` for locked sections. Details: §11a | Anyone opening the site sees real Delhi AQI + 72 h forecast with source + timestamp |
| **P3 Family & privacy** | Migrations + RLS, JWT verification, profiles, members CRUD, encryption, consent, `DELETE /me`. Onboarding, Family page, Settings | Add family members; delete account wipes everything |
| **P4 Plans & impact** | `risk`, `exposure`, `daily_plan`, `impact` + emission factors; `/plans`, `/impact`. `MemberPlanCard`, Member plan page, Impact page | Per-member daily plan + impact cards from real forecast |
| **P5 AI chat** | LLM gateway (providers.yaml, quota, circuit, privacy), orchestrator, templates (en + hi), `/chat` with `language`. Chat page | Ask "Can I take Dad for a walk this evening?" and get a best window + chart — in English, or in Hindi when हिन्दी is selected |
| **P6 Hardening** | Accessibility pass (axe, keyboard, screen reader), Playwright smoke journey in **both languages**, check every `en.json` key exists in `hi.json`, your Hindi review, performance budgets, error/empty states, docs | **Working prototype** demo-ready locally |

Each phase adds its English and Hindi text together (no "translate later" backlog); a test fails
if a key is missing from either file.

### 11a. Phase 2 in detail: air data + public site (decisions confirmed 2026-11-27)

Decisions: public Dashboard is the home page with a welcome strip for guests · Impact and Family
show a sign-in prompt to guests · guest chat allowed later (P5), ~10 messages/hour · Claude runs
the cache migration after showing the SQL · Recharts for the forecast · default Delhi, GPS only
on tap.

**Backend**

| File | What it does |
|---|---|
| `compute/grid.py` | lat/lon → 0.1° grid cell (≈ 11 km); used for privacy and as the cache key |
| `compute/aqi.py` | **Indian AQI (CPCB NAQI)** from concentrations: official breakpoints for PM2.5, PM10, NO₂, SO₂, CO, O₃; 24 h averages for PM/NO₂/SO₂ and 8 h max for CO/O₃ from hourly data; at least 3 pollutants incl. PM2.5 or PM10; overall AQI = max sub-index; returns category + dominant pollutant. Tested against CPCB worked examples and every breakpoint edge |
| `compute/advice.py` | Public, non-personal advice: CPCB health statement for the category, and the cleanest daytime window today (lowest-AQI hours, from the forecast). No member data |
| `tools/openmeteo.py` | Air-quality (hourly pollutants, past 24 h + 72 h forecast) and weather (wind, temperature, boundary-layer height). No key |
| `tools/geocode.py` | Open-Meteo city search (English + Hindi names) |
| `tools/openaq.py` | Nearest station within ~10 km (incl. CPCB) and its last 24 h hourly values; used for "now" only if it has ≥ 16 of 24 hours (CPCB minimum), otherwise Open-Meteo |
| `db/pool.py`, `db/cache.py` | asyncpg pool on `DATABASE_URL` (pooler-safe settings); `get/set` with `expires_at` |
| `db/migrations/0001_cache.sql` + `scripts/migrate.py` | Creates `schema_migrations` and `cache`. **RLS on, no policies**, so the public anon key can never read it via Supabase's REST API; only the backend's DB connection can |
| `api/geo.py`, `api/aqi.py` | `GET /geo/search`, `GET /aqi/current`, `GET /aqi/forecast`: public, per-IP rate limit, cached per grid cell (current 30 min, forecast 60 min, geocoding 24 h) |

Each tool: timeout, retry with backoff only on timeouts/429/5xx, typed `ToolError`, and a
fallback in the caller. If the cache DB is down, the API still works (cache is skipped).
If every source fails, the last cached reading is returned with `is_stale: true`.
Every reading carries `source`, `station?`, `observed_at` (UTC) and `is_stale` (> 2 h).

**Frontend**

| Piece | What it does |
|---|---|
| Routes | `/` = Dashboard (public); `/dashboard` → `/`; Landing page removed (content moves into the welcome strip); after sign-in → back to where you were, default `/` |
| `WelcomeStrip` | Guests only: one line on what Vaayora does + Sign in; hidden when signed in |
| `LocationSearchPill` | "Where" (city search with suggestions, "Use my location") + "When" (Today / Tomorrow). "Who" arrives with family data in P3/P4 |
| `AqiHeroCard` | Big AQI number, category word + icon (never colour alone), dominant pollutant, source + station + "updated 12 min ago", stale badge |
| `AdviceCard` | Today's general advice: category health statement + cleanest window; "not medical advice" line |
| `ForecastChart` | Recharts bars for 72 h coloured by CPCB category, best window marked; **Table** toggle and one-sentence text summary; lazy-loaded |
| `PollutantGrid`, `WeatherStrip` | Six pollutants with units, dominant highlighted; wind, temperature, boundary layer with a plain "why today" line |
| `SignInPrompt` | Replaces the redirect on Family / Impact (and Settings' account part) for guests |
| `lib/api.ts` | Only place that calls `fetch`; types generated from the backend OpenAPI (`npm run gen:api`); `@tanstack/react-query` for caching/retries |
| Guest location | Saved in localStorage only; Delhi by default |

Loading = skeletons in the final shapes; errors = plain message + Retry; English and Hindi for
every string (AQI categories and health statements in both).

**Tests**: written first. Backend: AQI breakpoints/edges, averaging, grid, each tool with respx
fixtures (success, timeout, 429, bad data), fallback chain, cache hit/miss/DB-down, rate limit,
endpoints. Frontend: components with MSW, guest vs signed-in views, chart/table toggle, axe,
both languages. Coverage ≥ 85 % overall, ≥ 95 % `compute/`.

**Out of scope for P2**: family plans, Who segment, impact numbers, chat (P3–P5).

---

### 11b. Phase 4 in detail: plans & impact (done, PR #6)

Decisions: trip distance **estimated from travel minutes** × typical city speed per mode (shown as
"about") · purifier = **calculator, nothing saved** · "Mark as done" **saved** with monthly totals ·
plans shown on the **signed-in Dashboard** ("Today for your family") **+ a plan page per person**.

**Rules carried over from P3 reviews:** masks give **no** protection credit for ages 0–5 (not
advised) and reduced credit for 6–12 (poor fit); every plan carries the "not medical advice —
see a doctor if…" line. No diagnosis: plans talk about exposure and timing only.

**Backend: compute (pure, no I/O, ≥ 95 % tested, table-driven incl. AQI 0, 500+, missing hours)**

| File | What it does |
|---|---|
| `compute/factors.yaml` | Every number with its source: breathing rates by age band and activity (US EPA Exposure Factors Handbook 2011, ch. 6), mask filtration by type with fit (published fit-test studies), typical urban speeds per mode, emission factors per passenger-km (CO₂, PM2.5) for car petrol/diesel, two-wheeler, auto (CNG), bus, metro, walk/cycle (India GHG Platform / ARAI / ICCT), everyday equivalents. Loaded once, validated by a Pydantic model |
| `compute/risk.py` | Sensitivity per member: **higher** (0–5, 60+, asthma, COPD, heart disease, pregnancy), **raised** (6–17, allergies), **typical**. Hourly risk level (`low / moderate / high / very_high`) from the hour's AQI category following CPCB's health statements (sensitive groups move up one level from "Satisfactory"). Conditions are used only with health consent, decrypted in the request |
| `compute/exposure.py` | Inhaled PM2.5 dose (µg) = concentration × breathing rate × hours × (1 − mask credit). "Exposure avoided" = the member's usual outdoor time spread over the day vs. the same minutes in the cleanest window with the advised mask; returns µg and % |
| `compute/daily_plan.py` | Per member, as **codes + numbers** (frontend translates): mask advice (`none_needed / n95_advised / not_for_age`), outdoor advice (`ok / shorten / avoid`), best window today, school/office notes (e.g. outdoor sport → indoors at Poor+ for children), indoor tips (windows shut at peak hours, purifier on), one low-emission tip from the travel mode, exposure avoided, `disclaimer: true` |
| `compute/impact.py` | Options from travel mode + estimated km (car → metro/bus/carpool, two-wheeler → bus/metro, short trips → walk/cycle, "work/study from home today"): CO₂ kg and PM2.5 g saved per day and per month, plus an everyday equivalent |
| `compute/purifier.py` | Room volume (area × height, default 2.8 m) and CADR → air changes per hour → minutes to remove 90 % of particles (well-mixed room model, AHAM CADR), with presets for "I don't know" (small / medium / large purifier and room) |

**Backend: API & data**

| Endpoint | Notes |
|---|---|
| `GET /plans/today` | Signed in. Home area required (`409 home_required` → UI links to Settings). Uses the home cell's forecast (cached) + members; returns each member's plan plus the AQI source, timestamp and stale flag |
| `GET /plans/{member_id}?day=today\|tomorrow` | One member's plan + hourly risk for the chart |
| `GET /impact/options` | Options per member with savings (codes + numbers) |
| `POST /impact/actions` | `{member_id, option}`; the **server recomputes** savings (client numbers never trusted); once per member, option and local day (`409 already_done`) |
| `GET /impact/summary` | This month's totals (CO₂ kg, PM2.5 g, actions count) |
| `GET /purifier?room_m2&cadr_m3h&height_m` | Public, stateless, rate-limited calculator (keeps all maths on the backend) |
| `migrations/0003_actions.sql` | `actions(id, family_id → families cascade, member_id → members cascade, option, local_date, co2_kg, pm25_g, created_at)`, unique `(member_id, option, local_date)`; same lock-down as 0002 (no anon/authenticated access, RLS owner policy as backup). I show the SQL and run it on Supabase after your OK |

**Frontend**

| Piece | What it does |
|---|---|
| Dashboard (signed in) | "Today for your family": one short `MemberPlanCard` per person (mask, best time out, outdoor advice), source + time; links to the plan page. Guests see the dashboard as today |
| `/family/:id/plan` | Full plan: the advice list, exposure avoided, hourly risk chart (Recharts, lazy) **with a table view and a text summary**, disclaimer |
| `/impact` | Options per person with "about" CO₂ / PM numbers and an everyday equivalent, **Mark as done**, this month's totals, purifier calculator. Guests keep the sign-in prompt; the calculator is public |
| i18n | All new codes in en + hi in the same change |

**Tests:** compute tables at every boundary; API tests against the disposable Postgres (cross-user
isolation for plans and actions, home required, already done, server-side recompute); frontend
tests with axe for the new cards, plan page, impact page and calculator.

**Review:** `domain-reviewer` checks every factor, threshold and the health wording before you
see it; security and a11y reviewers as usual.

**Risks:** factor values vary across sources, so each one is cited and shown as "about".
Initial JS is at the 200 KB limit, so the new pages and the chart stay lazy-loaded (initial size
must not grow).

### 11c. Phase 5 in detail: AI chat (done, PR #7)

Decisions: **own small AI client** on httpx (all three providers speak the OpenAI-style chat
API) instead of LiteLLM, so CLAUDE.md is updated to match · **guests may chat** about air only
(~10 messages/hour per IP); family questions get a sign-in reply built by code · Ollama is not
installed, so routing uses Groq's small model with the keyword fallback.

**Models** (checked against the live model lists on 2026-11-28; ids live in `providers.yaml`):

| Role | Provider · model | Health data? |
|---|---|---|
| Router (intent → JSON plan) | Groq `openai/gpt-oss-20b` | never sent: only the question, names already replaced |
| Answers | Groq `openai/gpt-oss-120b` (compare with `qwen/qwen3.8-27b` on Hindi during build; keep the better one) | yes, anonymised |
| Backup, non-health only | Gemini `gemini-3.5-flash-lite` | no |
| Last resort, non-health only | OpenRouter `google/gemma-4-31b-it:free` | no |
| Everything down | template answer built from the same facts (en + hi) | — |

**The rule that matters:** code works out every fact (AQI, risk, best window, mask advice,
savings) with the Phase 2–4 compute; the AI only puts those facts into words. At most 2 AI calls
per message (router + answer), and common questions skip the AI entirely.

**Backend**

| File | What it does |
|---|---|
| `llm/providers.yaml` + `llm/config.py` | Providers, models, roles, free-tier limits (requests/min, requests/day, tokens/day). Config, not code; validated at start-up |
| `llm/client.py` | One OpenAI-style chat call: timeout, JSON mode for the router, typed errors (rate-limited, unavailable, bad output) |
| `llm/quota.py` | Per-provider counters (minute in memory, day in Supabase `llm_usage`); a provider is skipped *before* it hits its limit. Groq/Gemini daily reset times respected |
| `llm/circuit.py` | After repeated 429/5xx a provider is skipped for a few minutes |
| `llm/privacy.py` | Before any cloud call: names → "member A/B", age → band ("60+"), conditions → general words, no coordinates or place below city level. ≥ 95 % tested |
| `llm/gateway.py` | Picks the provider per task in the order above; **health → Groq only**; counts calls; returns "no answer" → template |
| `orchestrator/keywords.py` | Fast path in English, Hindi and Hinglish ("AQI kitna hai", "हवा कैसी है", "mask chahiye?") → no AI call |
| `orchestrator/router.py` | AI returns `{intent, member, time_window, needs}` validated by Pydantic; invalid → retry once → keywords |
| `orchestrator/executor.py` | Runs only what `needs` asks for, in parallel: current AQI, forecast, family plans, impact options |
| `orchestrator/validator.py` | Stale data (> 2 h) flagged, missing data → safe wording, units/ranges checked |
| `orchestrator/responder.py` + `prompts/*.md` | Answer from the verified facts only, in the chosen language; **number guard**: if the reply contains a number that is not in the facts, the template answer is used instead |
| `orchestrator/templates.py` | No-AI answers for every intent, en + hi, with the "not medical advice" line where needed |
| `orchestrator/formatter.py` | Reply + chart data built by code (e.g. hourly risk for "Can I take Dad out this evening?") + sources + time |
| `api/chat.py` | `POST /chat` `{message ≤ 500 chars, history ≤ 4 turns, language, lat?, lon?}` → `{reply, facts, chart?, sources, disclaimer?, mode: fast/ai/template, language}`. Login optional; guests limited to air intents and ~10/hour per IP; signed-in users ~30/hour |
| `migrations/0004_llm_usage.sql` | `llm_usage(provider, day, requests, tokens)`, locked down like 0002/0003. I show the SQL and run it after your OK |

Privacy and safety: message text is never logged (only intent, mode, provider, timing); no chat
history is stored on the server; user text goes only in the user role, never into the system
prompt; health questions get the "not medical advice — see a doctor if…" line; no diagnosis.

**Frontend**

| Piece | What it does |
|---|---|
| `/chat` page | Message thread in a polite live region, composer (Enter to send, 500 chars), suggested questions (en/hi), typing indicator, "clear chat" |
| Assistant message | Reply, sources + time, stale flag, optional chart with a table view, disclaimer for health answers, a quiet label when the answer is an offline (template) one |
| Guests | Air questions work; family questions show the sign-in reply; a short note explains it |
| Language | Sends the selected language; replies come back in English or Hindi |

**Tests:** providers mocked (no live calls): health never reaches Gemini/OpenRouter; all
providers down → template; ≤ 2 AI calls per message; no names, exact ages or coordinates in
any outgoing payload; number guard; invalid router JSON → retry → keywords; prompt-injection
attempts can't change facts or reach family data as a guest; Hindi and Hinglish fast path;
frontend thread, live region, chart table, axe.

**Review:** security (privacy routing, injection, limits), domain (health wording, no
diagnosis), accessibility. **Risks:** free-tier limits change (config, quota guard); Hindi
quality of free models (compare two, templates as floor); the chat page stays lazy-loaded so
the first download doesn't grow.

### 11d. Phase 5 addition: today's chat history (done, PR #7)

Decisions: signed-in users' chat is **saved to their account in Supabase for the current day
only** and deleted automatically once the date changes · guests keep the chat **only until the
tab closes** (browser session storage, never on the server).

**What the user sees**
- Leave the Chat page and come back (or reload, or open it on another device): today's
  conversation is still there, with its charts, sources and disclaimers.
- Next day: the chat starts empty; yesterday's messages are gone from the server.
- "Clear chat" deletes today's saved messages too. Signing out clears what's on screen.
- The privacy notice and Chat page say so: "Today's chat is saved to your account and deleted
  automatically the next day."

**Database (`0005_chat_messages.sql`, I show the SQL and run it after your OK)**
- `chat_messages(id, user_id → auth.users on delete cascade, local_date, role, language,
  body_enc, created_at)`, index on `(user_id, local_date, created_at)`.
- `body_enc`: the message (and, for answers, the reply with its chart, sources, disclaimer)
  **encrypted** like health details (messages can mention symptoms or conditions), bound to the
  user id so a row can't be moved to another account.
- Same lock-down as 0002/0003: no access for Supabase's public API roles, RLS owner policy as a
  second line of defence. `DELETE /me` removes everything (cascade).
- At most 200 saved messages per user per day (the chat limit is 30 an hour anyway).

**Deletion ("today only")**
1. Every chat request deletes that user's messages from earlier dates first, so coming back the
   next day starts clean straight away.
2. Safety net: at most once an hour the backend deletes any message older than 48 hours for all
   users (covers people who never come back). The daily GitHub job (P10) will do it too.
3. "Today" is the user's local date, sent by the browser and accepted within a day of UTC (the
   same rule as "Mark as done").

**Backend**
- `POST /chat` (signed in): saves the question and the answer after replying (if saving fails,
  the answer is still returned). Body gains `local_date`.
- `GET /chat/history?local_date=` → today's messages for the signed-in user.
- `DELETE /chat/history?local_date=` → "Clear chat".
- Nothing new goes to any AI: the AI still gets only the last 4 turns, anonymised, as now.
  Saved messages are never logged.

**Privacy notice**
- One sentence added to the consent text and to Settings → Privacy. Because this is new data
  handling, the consent version is bumped: existing users see the updated notice once and tick
  the box again (the same flow as any change to the terms).

**Frontend**
- Chat page loads today's history when signed in (skeleton while loading), shows saved charts
  and sources; "Clear chat" asks the server to delete; date change → empty chat.
- Guests: conversation kept in session storage for the tab, cleared on tab close and on
  sign-in/sign-out. Never sent to the server as history storage.
- Updated intro text in English and Hindi.

**Tests**: stored messages are encrypted (no readable text in the table), one user can't read
or delete another's history, yesterday's messages are deleted on the next request, the 48-hour
clean-up, the daily cap, `DELETE /me` wipes history, guests are never stored, the failed-save
path still answers; frontend restore on revisit, clear, guest session storage, date change,
axe. **Review**: security (encryption, isolation, deletion), accessibility.

**Docs**: CLAUDE.md and the plan currently say "no server-side chat memory"; updated to "today's
chat only, encrypted, deleted the next day".

### 11e. Phase 6 in detail: hardening (decisions confirmed 2026-11-28, awaiting PROCEED)

Decisions: end-to-end tests **fully mocked** (Supabase sign-in and our API faked inside
Playwright; no real accounts, runs in CI) · Hindi reviewed through a **private review page**
(every phrase, English next to Hindi, by screen; mark OK or type a better version) · include
**re-enter password before deleting the account** and a **contact line** in the privacy notice.

Goal: a demo-ready prototype that runs locally, works for keyboard and screen-reader users in
both languages, stays within its performance budget and explains every error plainly.

**1. End-to-end journeys (Playwright, English and Hindi, desktop and 320 px phone)**
| Journey | Checks |
|---|---|
| Guest | Dashboard loads AQI + forecast, place search, "Use my location" (faked), chart ↔ table, Today/Tomorrow, chat with a suggested question, sign-in prompts on Family/Impact |
| New account | Sign up → setup card → consent → home area → add two people → Dashboard family plans |
| Signed-in day | Full plan page, Impact "mark as done" + monthly total, purifier calculator, chat question about a family member, leave and return (history kept), Clear chat |
| Settings | Change home area, health details off/on, language switch persists, delete account (with password) |
| Failure | API down → plain error + Try again everywhere; AI down → offline-answer note; slow server (Render cold start) message |
Every page in every journey also runs **axe** (no violations) in both languages.

**2. Accessibility pass**
- Keyboard-only run of all journeys (focus order, visible focus, no traps, skip link).
- 320 px and 200 % zoom on every page: no horizontal scroll, nothing clipped (screenshots).
- Reduced motion respected everywhere; contrast check of every token pair in use.
- A short screen-reader checklist (VoiceOver on Mac) for you to try on the key pages; I fix
  whatever you find.
- Remaining small items from reviews: one shared segmented toggle (Dashboard day switch,
  Login), consistent error styling.

**3. Performance**
- Pin the budget (≤ 200 KiB gzip initial JS) in WORKFLOW.md and add a **CI size check** so a
  pull request fails if it grows past it.
- Trim the first download: load the Supabase sign-in client only when needed (largest
  piece of the entry chunk), so later features have room.
- Lighthouse (mobile) on Dashboard, Chat and Plan: Performance ≥ 85, Accessibility = 100.
- Render free tier sleeps: the frontend pings `GET /health` on load and shows "Waking up the
  server, this can take up to a minute" instead of a long blank wait.

**4. Error and empty states**
- Review every screen for: no data yet, API down, AI down, rate limited, stale data, signed
  out, no family, no home area. Each gets a designed state with one clear action.

**5. Security extras**
- **Re-enter password to delete the account**: the Delete dialog asks for the current
  password; the backend refuses `DELETE /me` unless the sign-in is fresh (re-authenticated
  within the last 5 minutes, checked from the token's auth time). Tests for both.
- **Contact line**: "Questions about your data: <email>" in the consent text and Settings
  (en + hi). Done without a consent version bump: the line only appears once a contact e-mail
  is configured, and it changes no terms (review note, 2026-11-28).

**6. Hindi review**
- A private review page (artifact) listing every English phrase with its Hindi, grouped by
  screen, where you mark OK or type a replacement. I apply your edits, re-run the checks, and
  you confirm in the app.

**7. Docs**
- `README.md`: what Vaayora is, setup (uv, npm, `.env` names via check_env), running, tests,
  migrations, architecture diagram, privacy rules.
- Add `docs/PLAN.md` (referenced by CLAUDE.md but missing): the product plan as built.
- Update PROGRESS, decisions and the deferred list.

**Not in this phase**: RAG (WHO/CPCB/GRAP sources), symptom check-ins, deployment (Render +
Vercel + daily job) — later phases.

**Milestone**: the whole app works end to end on your laptop in English and Hindi, all
journeys and axe checks pass in CI, budgets enforced.

### 11f. Phase 7 in detail: personalised family plans (PROCEED 2026-11-28; built on `feat/p7-personalised-plans`)

Decisions (from our discussion; please confirm on approval):
- **1A** AI explanations are **on by default**; an account setting turns them off.
- **2A** Two optional yes/no questions per person: *carries a reliever inhaler* and
  *gets breathless easily on bad air days*.
- **3A** Phase 6 is finished and merged first.
- Code still decides every action, time, number and risk level. The AI only explains them.
- Health-related AI text goes to **Groq only**, after anonymising; never Gemini or OpenRouter.
- No new medical data beyond the two yes/no questions (no medicine names, reports or notes).

Goal: each person's full plan reads as if written for their own day, explains *why*, and still
works with every AI provider down.

**1. "Their usual day" (new profile details, all optional)**
| Detail | Stored as | Used for |
|---|---|---|
| Routine items (max 6): morning walk, school, office, travel out, travel back, play/sport, exercise | kind + start hour + length in minutes + effort (light / moderate / hard) | Risk at *their* hours; "move your 6 am walk to 3–5 pm" |
| Reliever inhaler | yes / no (health: encrypted, only with health consent) | On days when *their own* risk is Moderate or worse, a fixed line from code: "keep your inhaler with you, as your doctor advised" (caregiver version for children and people over 60: "keep their inhaler with them"), plus "if it's needed more than usual, see a doctor". Never when or how much to use it. If "yes" with no condition recorded, the form suggests adding one, and the person is treated as at least "raised" |
| Breathless easily on bad days | yes / no (health: encrypted, only with health consent) | Moves them one sensitivity step stricter, capped at "higher" (no change for people already there) |
| Home: purifier + its CADR + room size (family level) | numbers, reusing the purifier calculator | "Run the bedroom purifier from 8 pm, at least about 25 min to clean, longer if windows leak" |
| Sleeps in the purifier room | yes / no per person | Whether the purifier line applies to them |

Times are stored rounded to the hour. Migration `0006` adds the columns; the edit form gains a
"Their usual day" step. Every field can be skipped, and the plan works as today without them.
Both yes/no answers are health data: deleted with the rest when health details are turned off
and on `DELETE /me` (added to `_delete_health`), with tests.

**2. Rules (code, no AI)**
- `compute/routine.py`: for each routine item, the worst risk across its hours.
  - **Movable** items (walk, play/sport, exercise): keep, move (to the best window that fits its
    length, inside 07:00–19:00), shorten, or swap for an indoor option. On High or Very high
    risk, "hard" effort is always swapped for an indoor option (CPCB advisory: avoid heavy
    exertion).
  - **Fixed** items (school, office, travel out/back): never moved; they get mask, travel mode
    and the existing school/office notes for their hours.
- Effort maps straight onto the EPA activity levels already in `factors.py` (absolute breathing
  rates by age): light → light, moderate → moderate, hard → high intensity. Add the age-specific
  high-intensity rates from the EPA Exposure Factors Handbook 2011, Table 6-2, with the
  citation. No extra multiplier on top (it would count activity twice).
- Daily plan gains `routine_advice`, `inhaler_reminder`, `purifier_advice`, and a 5-day
  `outlook`. The forecast fetch grows from 72 h to 120 h for this; days 4–5 are less reliable,
  so they show the category only ("less certain"), never an exact best window.
- Unit tests for every rule, including "no routine given" and "all hours unknown".

**3. AI explanations (Groq only, 1 call per person per day)**
- `GET /plans/{member_id}/story?day=today|tomorrow` returns fixed fields: `brief`
  (≤ 2 sentences), `routine_lines` (1 per routine item), `card_why` (1 sentence per action card),
  `home` (≤ 2 sentences), `outlook` (1 sentence), plus `source: ai | template | off`.
- **Sent** (anonymised): "member A", age group, condition types, the two yes/no answers,
  routine (rounded hours), the computed plan, air category, main pollutant, wind, temperature,
  language, and who it is written to (the caregiver for a child or a person over 60, the person
  for an adult).
  **Never sent**: name, exact age, coordinates, e-mail or account ID, other members, free text.
- **Checks before showing** (any failure → that field falls back to the template text):
  - valid JSON in the fixed shape, within the length limits;
  - every number and time appears in the facts;
  - banned topics: diagnosis, symptom reading, medicine names or doses, "safe / no risk"
    promises, brands;
  - no contradiction: wording that says "go out" on hours the code marks avoid, and the reverse.
- The "not medical advice — see a doctor if…" line (en + hi) is a fixed field added by code,
  never written by the AI.
- Generated only when the person's full plan page is opened (never for every member on the
  Dashboard), so each story is one Groq call that someone asked for.
- Saved encrypted in Supabase (`plan_stories`), keyed by person, day and a hash of the *derived
  plan* (actions, windows, risk levels, categories), not raw AQI values, so the hourly forecast
  refresh doesn't trigger a new call unless the advice changes. Deleted the next day by the
  hourly purge job.
- Prompt in `orchestrator/prompts/plan_story.md`, in English and Hindi.
- Settings: "AI-written explanations" switch (on by default). The page labels AI text
  "Written by AI from Vaayora's data".
- Consent text mentions that anonymised plan details go to Groq; the consent version is bumped,
  so existing accounts see the consent screen once more.

**4. Full-plan page redesign**
- **Summary** at the top: one sentence for the day, risk badge, best time out as the focal
  point; chips showing why (60+ · asthma · metro 40 min) with an Edit link.
- **Member switcher**: move between family members without going back.
- **24-hour timeline**: one strip coloured by risk (with category words, not colour alone),
  their routine items marked on it, best window highlighted, a "now" line. Table view stays.
- **Action cards**: Going out, Mask, At home, Getting around, each with one action and a
  "Why?" that opens the explanation.
- **Exposure bars**: usual day vs following the plan.
- **5-day outlook** strip for this person.
- **Mark as done** on the travel card, linked to the Impact page.
- All text in en + hi; works at 320 px, keyboard and screen reader; axe clean.

**5. Tests**
- Backend: rules, story validator (each banned case), privacy (nothing identifying in the
  prompt), Groq-only routing for stories, cache hit and miss, fallback when Groq is down.
- Frontend: unit tests for each new component, plus the Playwright journey extended to the new
  page with the AI on, off and down, in both languages.

**Not in this phase**: symptom check-ins (P9), RAG sources, deployment.

**Milestone**: opening Dad's full plan shows advice for his own walk and commute times, a
timeline of his day, and short explanations, all in English or Hindi, with the plan still
complete when the AI is off or down.

**As built (differences from the draft above)**
- Wind and temperature are not sent to the AI: they change every hour and would make the
  saved explanation expire hourly. The facts carry the air categories and decisions instead.
- The outlook strip shows the next 4 days (today is the page itself); the forecast fetch is
  6 days (today + 5) for plans, while the public forecast stays 72 h.
- "Mark as done" stays on the Impact page; the travel card links there.
- Consent version is now `2026-11-28.2` (the AI-explanation sentence), so existing accounts
  see the consent screen once more.
- The story checks are best effort for wording (banned topics, encouragement on stay-in
  days); numbers, times, length, language and "a move names the new time" are strict. The AI
  never mentions the inhaler (the app shows its own line).
- Review fixes (2026-11-28): travel parts of the day carry the plan's mask advice (never a mask
  under 6); a move into a still-high slot also says "keep it short" (and counts half the time);
  the outlook starts after the plan's own day; the bedroom purifier line looks at the whole day
  and night; today's moves never start in an hour already under way.
- Stories: the saved key is a keyed HMAC (not a plain hash of health words); a story is saved
  only if the member, the AI setting and health consent are unchanged since it was started;
  editing a member's health details removes their saved stories; at most 20 AI story calls per
  account per day (`story_usage`, migration 0006) and none once Groq's daily quota is 70 % used
  (the rest stays for chat); the page waits up to 2.5 s for the story so it doesn't jump.

### 11g. Phase 7b in detail: air map on the Dashboard (PROCEED 2026-11-29; built on `feat/p7b-air-map`)

Goal: on the Dashboard, a good-looking map of the air around the chosen place (searched city
or "Use my location") that shows at a glance whether the smog is everywhere or only nearby,
where the monitors are, which way the wind carries it, and how it changes over the next days.

Defaults I've assumed (change any of them before PROCEED):
- **Where:** a map card on the Dashboard, under "Air now" (no separate page).
- **What:** your area, a 3D air-quality surface, ground stations, wind and a time slider.
  Fire hotspots (NASA FIRMS) come later.
- **3D style:** a tilted view with raised air-quality tiles plus 3D buildings when zoomed in,
  and a Flat / 3D toggle (Flat is also used with reduced motion or on phones without WebGL).

**1. Map technology (free, no key)**
- MapLibre GL JS `6.18.0` (open source, WebGL) with OpenFreeMap vector tiles (free, no key,
  no sign-up; attribution "© OpenFreeMap © OpenMapTiles, data © OpenStreetMap contributors").
- A custom light style matching the design (white canvas, soft greys, ink labels); AQI colours
  only on the data, always with the category word.
- Loaded only when the map card comes into view (its own chunk, about 220 KiB gzip), so the
  first download stays as it is (budget 200 KiB, now 147 KiB).

**2. Backend: `GET /aqi/map?lat=&lon=` (public, rate-limited like `/aqi/*`)**
- The browser sends the grid-cell centre only (as today); nothing exact is stored or logged.
- **Surface:** a 5 × 5 block of ~11 km cells around it (about 55 km across). One Open-Meteo
  call for all 25 points (multi-location request); the CPCB AQI computed per cell per hour by
  our existing compute code (same method as "Air now"), for now + the next 72 h.
- **Summary (code, not the browser):** worst and cleanest cell with direction and distance
  ("north-east, about 20 km"), and whether the area is mostly the same category.
- **Stations:** up to 8 OpenAQ monitors within 25 km with their latest hourly PM2.5 (µg/m³),
  name, time and distance; older than 2 h marked stale. Shown as "latest hourly PM2.5", not as
  an official AQI (that needs a 24-hour average).
- **Wind:** speed and direction for the centre cell per hour (adds `wind_direction_10m` to
  the weather request).
- Source and time on everything; cached per centre cell for 60 min (OpenAQ 30 min); when
  OpenAQ is down the map still shows the surface and says stations are unavailable.

**3. Frontend: "Air around you" card**
- **Map:** raised tiles per cell (height and colour by AQI category), your area outlined with
  a marker (AQI number, category word, icon), station pins with PM2.5, a wind arrow, 3D
  buildings at street zoom; Flat / 3D toggle; zoom buttons; no auto-spin.
- **Time slider:** now → +72 h in hourly steps (a range input with the hour as its label);
  the tiles and the wind arrow follow it; the summary line says what the chosen hour shows.
- **Text first:** a one-line summary above the map, and a "Table" view listing every cell
  (direction, distance, AQI, category) and every station, so nothing depends on the picture.
- **Phones and access:** works at 320 px (map height adapts, controls 44 px), keyboard
  reachable controls, map labelled as an image of the area with the table as its text
  version, reduced motion = no fly-to animation and Flat view. No WebGL = table only, with a
  short note.
- English and Hindi throughout (map labels come from OpenStreetMap; our overlay text is
  translated).

**4. Tests**
- Backend: multi-location Open-Meteo parsing, per-cell AQI, summary directions, stations
  parsing and staleness, OpenAQ down, caching, rate limit (respx, no real network).
- Frontend: summary, table, time slider and toggle (MapLibre mocked in unit tests); axe.
- Playwright: the Dashboard with the map card at desktop and 320 px, en + hi, map tiles served
  by a local fake style (no real network), axe on the page.

**Not in this phase:** fire hotspots, a full-screen map page, animated wind particles, a
"cleanest route" planner.

**Risks**: OpenFreeMap is a free community service (no SLA): if tiles fail, the card still
shows the summary and table. MapLibre needs WebGL (fallback above). OpenAQ free limits: at most
1 + 8 calls per area per 30 min, cached.

**Milestone:** searching "Noida" or tapping "Use my location" shows a tilted 3D map of the
area's air for the next 72 hours with stations and wind, plus the same facts as text, in
English and Hindi, without slowing the first page load.

**As built**
- OpenFreeMap "positron" (light) style; our layers sit under the place names so towns stay
  readable. Monitors are small numbered dots matching a numbered list under the map (long
  values on the map overlapped); "Your area" is a callout above its point.
- The map chunk is about 295 KiB gzip (more than the 220 estimated), loaded only when the card
  is near the screen; the first download is unchanged (147 KiB of 200).
- The map is a labelled group (it has its own zoom / compass / credit buttons), described by
  the same sentence that sits above it; Table view lists all 25 squares nearest first.
- Wind for the centre square only; the map's own calculations are all in the backend
  (`compute/area.py`: block, directions, distances, per-hour worst / cleanest).
- You are here (2026-11-29, user request): the map marks the exact point the browser already
  has: "You are here" after Use my location / Show where I am, or the searched place's name
  for a search. Monitor distances are measured from it in the browser. The exact point is
  never sent, stored or logged; the API still only receives the ~11 km cell. A saved home is
  only a cell, so the card offers "Show where I am" (this visit only).
- Review fixes (2026-11-29):
  - Honest about the model: CAMS global has ~44 km detail, so the summary names a direction
    only ("Air looks worst to the north-east: about 420 (hourly estimate)"), ties go to your
    own area, values within 15 AQI points read "about the same", and a note explains how these
    hourly squares differ from the official 24-hour AQI above.
  - Protecting the free quotas: a new map costs ~27 Open-Meteo calls, so new map builds are
    capped app-wide (8 / min, 120 / h; cached maps always served), the map has its own per-IP
    limit (10 / min), covers India only (422 `outside_coverage` elsewhere), and its OpenAQ
    lookups use their own share of the OpenAQ budget so "Air now" keeps priority.
  - Robust: wind failing no longer fails the map; one monitor failing no longer hides the
    others; PM2.5 readings older than 3 h are left out; hours already past are dropped; calm
    wind (< 3 km/h) is decided by the backend.
  - Presentation: the card sits below the family plans and forecast, starts as a table on
    data-saving / slow / low-memory phones, uses one "3D / Flat / Table" control, a skeleton
    shaped like the card, a fuller legend (categories with icons, your area, monitors),
    "At <time>:" once the slider moves (announced once it settles), translated map controls
    with 44 px targets, credits folded by default, and a privacy line about OpenFreeMap (also
    in the consent text and the footer).

### 11h. Phase 10 in detail: launch on free hosting (draft 2026-11-29, awaiting PROCEED)

Decisions so far: **free tiers only** (Railway considered and declined: ~$5/month). Frontend on
**Vercel**, backend on **Render** (free web service), data and sign-in on **Supabase** (as now),
scheduled work on **GitHub Actions**, keep-awake pings from a free uptime service.

Goal: Vaayora live on the internet at free addresses (`https://<name>.vercel.app` for the app,
`https://<name>.onrender.com` for the API), deploying automatically on every merge to `main`,
with the security settings our reviews asked for before real users arrive.

**0. Before launch**
- Commit and merge the pending "You are here" pin + search-bar work (branch
  `feat/p7b-you-are-here`), and the Hindi review edits if they are ready.

**1. Backend on Render (code + config: me)**
- `render.yaml` (Render "Blueprint"): Python 3.12, build `pip install -r requirements.txt`,
  start `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (no `--forwarded-allow-ips='*'`),
  health check `GET /health`, auto-deploy from `main`, region Singapore (closest free region to
  India).
- Production settings: `APP_ENV=production` (API docs hidden, HSTS on), `TRUSTED_PROXY_HOPS=1`
  (per-visitor limits see the real address behind Render's proxy), `ALLOWED_ORIGINS` = the exact
  Vercel address (no wildcards; the app refuses them).
- Migrations stay a manual, approved step (Render's free plan has no pre-deploy step); all six
  are already applied.

**2. Frontend on Vercel (code + config: me)**
- `frontend/vercel.json`: build `npm run build`, output `dist`, every route falls back to
  `index.html` (the app's own routing), long caching for hashed files.
- Security headers on every page: Content-Security-Policy allowing only our API, Supabase, the
  map tiles (`tiles.openfreemap.org`) and our own files and workers; `frame-ancestors 'none'`;
  HSTS; `X-Content-Type-Options: nosniff`; `Referrer-Policy: strict-origin-when-cross-origin`;
  `Permissions-Policy` allowing location for our own page only. Checked on a Vercel preview
  before going live (map, sign-in, chat, location all working).
- Frontend settings: `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`,
  optional `VITE_PRIVACY_CONTACT_EMAIL`.

**3. Daily maintenance (code: me; one secret: you)**
- A protected backend route `POST /internal/daily` (a long random token in a header, compared in
  constant time; 404 without it) that: deletes chat older than 48 h, saved AI explanations older
  than 48 h, story counters older than 7 days and cache rows expired for over 7 days. Running it
  daily also keeps the Supabase project active (it pauses after ~1 week of no activity).
- `.github/workflows/daily.yml`: once a day (08:00 IST), calls that route with retries (the
  server may be waking up). GitHub holds only the API address and the token; every database
  secret stays in Render.
- The daily AQI snapshot from the original plan needs its own table and is left for the trends
  phase (P9), where it is used.

**4. Keep the backend awake (you sign up; I give the exact settings)**
- A free uptime monitor (UptimeRobot) pings `GET /health` every 5 minutes, so visitors never see
  the one-minute wake-up. `/health` touches no database and no paid service. Running all month
  stays within Render's free 750 hours. (GitHub Actions is not used for this: every-5-minute runs
  would use up a private repository's free minutes.)

**5. Supabase for real users (dashboard: you; app change: me)**
- Authentication → URL configuration: Site URL and Redirect URLs = the Vercel address (plus
  localhost for development), exact addresses only.
- Turn **Confirm email** back on; minimum password length 8; leaked-password protection;
  **Secure password change** and **Secure email change** on.
- App change (me): sign-up always shows the same "check your email" message, whether or not
  the account exists (no account probing).
- Dedicated database user (me: SQL; you: run it with a password you choose): a `vaayora_app`
  role that can only read and write the app's tables (no schema changes, no other schemas), used
  by the live backend instead of the all-powerful `postgres` user. Migrations keep using the
  admin connection from your laptop.

**6. Docs and checks (me)**
- `docs/LAUNCH.md`: the step-by-step setup with screenshots-level detail, every setting name
  (never values), how to roll back (Render and Vercel keep previous deploys: one click), and how
  to run a migration safely.
- After deploy: a short smoke test against the live site (health, Air now for Delhi, the map,
  sign-in, a family plan, chat), the Playwright journeys against the Vercel preview, and a
  Lighthouse run on the live Dashboard.
- PROGRESS and README updated with the live addresses.

**Not in this phase:** a custom domain (can be added later on Vercel for free if you own one),
paid plans, the daily AQI snapshot table (P9).

**Risks:** free services can change their limits; Render free instances have 512 MB memory
(the app uses far less); OpenFreeMap has no uptime guarantee (the map falls back to its table);
if Supabase is paused anyway, it is resumed from its dashboard in a minute.

**Milestone:** opening `https://<name>.vercel.app` on a phone shows live air for Delhi, sign-up
with email confirmation works, a family plan and chat answer work, and the daily job and
keep-awake ping run on their own.

## 12. Known deviations & risks (please confirm on approval)

1. **Accent contrast**: white text on `#ff385c` is ~3.5:1 (WCAG AA needs 4.5:1 for 16 px text).
   Per your choice we keep it; axe will flag primary buttons — I'll record it as an accepted
   exception rather than silently change the colour.
2. **Red accent vs AQI red**: AQI "Poor/Very Poor/Severe" also use red. I'll keep AQI meaning
   clear with category words + icons on every AQI element.
3. **Desktop-first**: still responsive to 320 px width as required by WORKFLOW §5.5.
4. **Fonts**: Inter for English; Noto Sans Devanagari for Hindi (the design's font has no Hindi
   glyphs). Hindi text may need slightly larger line-height than the design's tokens.
4b. **Hindi translations**: I draft `hi.json`, the Hindi templates and the Hindi prompt rules;
   you (or a native speaker) review them in P6. LLM Hindi quality depends on the Groq/Gemini model.
5. **Backend DB role bypasses RLS**: authorization is enforced in the repository layer and tested;
   RLS is the second line of defence.
6. **Free-tier limits**: OpenAQ / Groq / Gemini rate limits handled by cache, quota tracker and
   templates; Supabase email sending limit affects sign-up testing (see §10).
7. **`docs/PLAN.md`** is still missing; this plan is based on `CLAUDE.md` and our discussion.
