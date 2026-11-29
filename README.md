# Vaayora

**Your family's guide through smog season.** Vaayora is a GenAI assistant that turns live and
forecast air-quality data into a personal daily plan for every member of a family. The plan
says whether to go out and when, which mask to wear, what to do about school or the office, how
to keep the air clean at home, and which lower-emission choice helps most. Every recommendation
is explained in plain words: how much polluted air you avoid, and how much CO₂ you save.

- **Live app:** https://vaayora.vercel.app
- **API:** https://vaayora-api.onrender.com (free server: the first request after 15 idle
  minutes takes about a minute while it wakes up)
- **Languages:** English and Hindi, switchable on every page

---

## Contents

1. [Overview](#1-overview)
2. [Chosen vertical](#2-chosen-vertical)
3. [Challenge expectations: how Vaayora meets them](#3-challenge-expectations-how-vaayora-meets-them)
4. [Key features](#4-key-features)
5. [Approach and logic](#5-approach-and-logic)
6. [How the solution works](#6-how-the-solution-works)
7. [Architecture](#7-architecture)
8. [Tech stack](#8-tech-stack)
9. [Project structure](#9-project-structure)
10. [The dataset](#10-the-dataset)
11. [The forecasting models](#11-the-forecasting-models)
12. [REST API reference](#12-rest-api-reference)
13. [Prerequisites](#13-prerequisites)
14. [Setup and installation](#14-setup-and-installation)
15. [Running locally](#15-running-locally)
16. [Build and deploy](#16-build-and-deploy)
17. [Testing](#17-testing)
18. [Documentation](#18-documentation)
19. [Roles and access](#19-roles-and-access)
20. [Security and compliance](#20-security-and-compliance)
21. [Focus areas: how Vaayora delivers](#21-focus-areas-how-vaayora-delivers)
22. [Assumptions](#22-assumptions)
23. [Copyright and licence](#23-copyright-and-licence)

---

## 1. Overview

Every winter, AQI in Delhi NCR and other north Indian cities stays "Poor" to "Severe" for weeks.
Families see a number, but not what to do about it:

- Can the children play outside today?
- When should grandfather take his walk?
- Which mask actually helps, and should a 4-year-old wear one?
- Should the windows be open? How long does the purifier need?
- Does taking the metro instead of the car make a difference?

The right answer differs **per person** (a child with asthma is not a healthy adult) and **per
hour** (smog usually peaks late in the evening and early in the morning, when the air is
still). Vaayora answers these questions for each family member, every day, from real data.

**Design principle: code decides, AI explains.** Every number and every decision (AQI, risk,
exposure, CO₂ saved, purifier time) is computed by tested Python code from measured and forecast
data. The AI models only put those verified facts into friendly words, and Vaayora keeps
working, with template answers, even when every AI provider is down.

## 2. Chosen vertical

**Urban air quality and health: a family smog assistant for Indian cities.**

| | |
|---|---|
| **Persona** | A parent or caregiver in a polluted Indian city planning the day for children, older relatives and family members with asthma, COPD, heart disease or pregnancy |
| **Secondary users** | Anyone who wants to check the air without an account; people with breathing conditions planning their own day |
| **Context the assistant uses** | Location (as an ~11 km grid cell), live and forecast pollution, wind and weather, each member's age group, health conditions (optional, with consent), travel mode and time, outdoor routine, usual mask and home purifier |
| **Decisions it makes** | Go out or stay in and when, mask type, school/office/outdoor-sport notes, windows and purifier timing, low-emission travel option, reliever-inhaler reminder |
| **Language** | English and Hindi |

## 3. Challenge expectations: how Vaayora meets them

| Expectation | How Vaayora delivers it |
|---|---|
| **Smart, dynamic assistant** | A chat assistant that understands questions in English and Hindi ("Can Dad walk this evening?", "क्या आज बच्चे बाहर खेल सकते हैं?"). It classifies the intent, fetches only the data it needs (forecast, family profile, computation), checks it, and answers with an hourly chart when useful. Plans update with every forecast refresh |
| **Logical decision-making from user context** | Each family member gets a sensitivity group from their age and conditions (CPCB health statements). Hourly risk = AQI category × sensitivity. Mask, timing, school and home advice follow explicit, unit-tested rules, so the same facts always give the same advice |
| **Practical, real-world usability** | Live data for any place in India, the cleanest 2-hour window to go out, a purifier time calculator, CO₂ savings of real travel options, a 3D "air around you" map, works on a 320 px phone, keyboard and screen reader, and is free to run |
| **Clean, maintainable code** | Layered backend (API → orchestrator → tools / compute / LLM / DB), pure compute functions, typed end to end (Pydantic v2, `mypy --strict`, TypeScript `strict`, API types generated from the backend schema), config in YAML, prompts in files, 844 automated tests |

## 4. Key features

**For everyone (no account needed)**

- **Air now:** AQI on the Indian CPCB scale with a category word, icon and colour, the main
  pollutant, every pollutant level, weather, and a "why today" note (low wind, shallow mixing
  layer). Every value shows its **source and time** and is flagged as stale after 2 hours.
- **72-hour forecast:** chart and table, the cleanest 2-hour window for going out, today and
  tomorrow.
- **Air around you:** a 3D/flat map of a 5 × 5 block of ~11 km squares with a time slider for
  the next 3 days, wind, nearby government monitors with their distance from you, and a
  "You are here" pin (the exact GPS point stays in the browser only).
- **Chat assistant:** air questions answered from computed facts, with sources.
- **Purifier calculator:** how long a purifier needs to clean a room.

**For signed-in families**

- **Family profiles:** nickname, age group, optional health conditions (consent and
  encryption), travel mode and time, usual mask, outdoor routine, home purifier.
- **Daily plan per person (today or tomorrow):** risk for the day and each hour, go out or not,
  best and worst hours, mask advice, school/office notes, home tips, a low-emission travel
  option, and the polluted air avoided by following the plan.
- **Full plan page:** the person's usual day re-planned hour by hour, a 5-day outlook, an
  optional AI-written explanation (Groq only, anonymised, checked field by field).
- **Impact:** low-emission options with CO₂ saved, "mark as done" and a monthly total, with
  everyday equivalents (e.g. trees' daily uptake).
- **Today's chat history**, encrypted and deleted the next day.
- **Account:** consent screen, settings, language, and "delete everything".

## 5. Approach and logic

### 5.1 Principles

1. **LLMs only plan and phrase; code computes.** AQI, exposure, risk, CO₂ and purifier times
   come from Python code and APIs, never from an AI model. The AI receives verified facts and
   explains them. A **number guard** rejects any AI answer that contains a number or time not
   present in the facts.
2. **At most 2 AI calls per message** (router + responder). Common questions ("AQI now?") are
   matched by keywords and use **no AI at all**.
3. **Health data goes only to Groq**, only after anonymisation, and never to Gemini or
   OpenRouter (their free tiers may use prompts for training).
4. **It must work with all AI providers down**: template answers are built from the same
   computed facts.
5. **No diagnosis.** Vaayora reports exposure and risk levels, not medical predictions; every
   health-related answer says "not medical advice".

### 5.2 Decision logic

| Step | Rule | Code |
|---|---|---|
| **AQI** | CPCB National AQI (2014): sub-index per pollutant by linear interpolation; 24-h mean for PM2.5, PM10, NO₂, SO₂; max 8-h mean for CO and O₃; AQI = highest sub-index with ≥ 3 pollutants incl. PM2.5 or PM10 | `compute/aqi.py` |
| **Sensitivity** | *Higher:* under 13, 60+, asthma, COPD, heart disease, pregnancy. *Raised:* 13–17, allergies. *Typical:* everyone else. "Gets breathless easily" moves a person one group stricter | `compute/risk.py` |
| **Hourly risk** | CPCB category × sensitivity group → low / moderate / high / very high (e.g. "Moderate" air is *low* risk for a healthy adult but *high* for a child with asthma) | `compute/risk.py` |
| **Best time outdoors** | Cleanest 2-hour daytime window in the forecast; outdoor advice uses the risk *in that window* | `compute/daily_plan.py` |
| **Mask** | From the day's highest daytime risk: optional at moderate, N95 from high. No mask under 6 (keep time outside short instead); child-size N95 for 6–12; for 60+, heart/lung conditions or pregnancy, "only if breathing stays comfortable, check with a doctor" | `compute/daily_plan.py` |
| **School / office** | Notes from the daytime peak (07:00–19:00), so one bad night hour doesn't cancel school | `compute/daily_plan.py` |
| **Exposure avoided** | Dose (µg) = PM2.5 × breathing rate (US EPA Exposure Factors Handbook, by age and effort) × hours × (1 − mask credit); "usual day" vs "following the plan" | `compute/exposure.py` |
| **Low-emission choice** | Distance from travel time × typical speed; CO₂ saved = (current − new mode) kg/km × km (Indian emission factors) | `compute/impact.py` |
| **Purifier** | Well-mixed room model: time to clean from CADR, room size and ceiling height | `compute/purifier.py` |

Every factor and its source is listed in one file, `backend/app/compute/factors.py`.

## 6. How the solution works

**Example:** *"Can I take Dad for a walk this evening?"*

1. **Anonymise:** "Dad" → "member A", age 67 → "60+", place → grid cell.
2. **Classify:** keywords catch simple questions; otherwise one small AI call (Groq) returns a
   JSON plan, validated with Pydantic:
   `{"intent": "activity_timing", "member": "member A", "when": "evening"}`.
   Invalid JSON → one retry → keyword fallback.
3. **Fetch in parallel:** Dad's profile (database) and the hourly forecast (Open-Meteo,
   cached per grid cell).
4. **Compute:** hourly risk for Dad (60+ → higher sensitivity), the cleanest evening window,
   mask advice.
5. **Validate:** data older than 2 h is flagged; a missing station falls back to the model;
   units and ranges are checked.
6. **Phrase:** one AI call (Groq, because it involves a person) words the verified facts. The
   number guard and safety lines are checked; on any failure a template answer is used.
7. **Format:** text plus an hourly chart built by code from the data, the source and time, and
   "not medical advice".
8. **Restore** "member A" → "Dad" in the browser's answer.

Result: *"The best window for Dad is 3–5 pm (moderate). After 7 pm the air turns very poor,
so avoid it. If he goes, a well-fitted N95 only if breathing stays comfortable."* with an hourly
chart.

## 7. Architecture

### 7.1 System architecture

```mermaid
flowchart LR
    subgraph Browser["Browser (React + TypeScript, Vercel)"]
        UI["Pages: Dashboard, Family, Plan, Chat, Impact, Settings"]
        MAP["Air map (MapLibre, lazy-loaded)"]
    end

    subgraph API["FastAPI backend (Render)"]
        R["Routers /aqi /geo /members /plans /chat /impact /me"]
        O["Orchestrator: router, planner, executor, validator, responder, templates"]
        C["Compute (pure Python): AQI, risk, exposure, plan, impact, purifier"]
        T["Tools: Open-Meteo, OpenAQ, geocoding"]
        G["LLM gateway: quota, circuit breaker, privacy filter"]
    end

    subgraph Data["Supabase"]
        AUTH["Auth (email + password)"]
        DB[("Postgres: family, encrypted health, cache, usage")]
    end

    EXT1["Open-Meteo (CAMS forecast + weather)"]
    EXT2["OpenAQ v3 (CPCB stations)"]
    EXT3["Groq / Gemini / OpenRouter (wording only)"]
    TILES["OpenFreeMap tiles"]

    UI -->|JWT| R
    UI --> AUTH
    MAP --> TILES
    R --> O --> C
    O --> T
    O --> G --> EXT3
    R --> C
    T --> EXT1
    T --> EXT2
    R --> DB
    O --> DB
```

### 7.2 Use case diagram

```mermaid
flowchart LR
    Guest(("Guest"))
    Parent(("Family owner"))
    Job(("Daily job"))

    subgraph Vaayora
        UC1["Check AQI now + source"]
        UC2["See 72-h forecast and best window"]
        UC3["Explore the air map"]
        UC4["Ask the chat assistant"]
        UC5["Calculate purifier time"]
        UC6["Give consent, set home area"]
        UC7["Manage family members"]
        UC8["View daily plan per member"]
        UC9["Read AI explanation of a plan"]
        UC10["Log low-emission actions, see impact"]
        UC11["Switch language"]
        UC12["Delete account and all data"]
        UC13["Clear expired data"]
    end

    Guest --> UC1 & UC2 & UC3 & UC4 & UC5 & UC11
    Parent --> UC1 & UC2 & UC3 & UC4 & UC5 & UC11
    Parent --> UC6 & UC7 & UC8 & UC9 & UC10 & UC12
    Job --> UC13
```

### 7.3 Request lifecycle: assistant question

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Web app
    participant API as POST /chat
    participant P as Privacy filter
    participant K as Keyword matcher
    participant GW as LLM gateway
    participant EX as Executor
    participant CMP as Compute
    participant V as Validator

    U->>FE: "Can Dad walk this evening?"
    FE->>API: message + language + JWT
    API->>P: anonymise (names, ages, places)
    P->>K: "Can member A walk this evening?"
    alt simple question (e.g. AQI now)
        K-->>EX: intent, no AI call
    else needs understanding
        K->>GW: AI call 1: route (Groq small model)
        GW-->>EX: validated JSON intent plan
    end
    par in parallel
        EX->>EX: forecast (cache or Open-Meteo)
        EX->>EX: profile (Postgres, decrypt in request)
    end
    EX->>CMP: hourly risk, best window, mask
    CMP->>V: facts
    V->>V: freshness, units, ranges
    V->>GW: AI call 2: word the facts (Groq for health)
    GW-->>V: answer, then number guard + safety lines
    alt AI down or check failed
        V->>V: template answer from the same facts
    end
    V-->>API: text + chart spec + sources
    API-->>FE: answer
    FE->>FE: restore "member A" to "Dad"
    FE-->>U: answer, chart, source, disclaimer
```

### 7.4 Assistant routing

```mermaid
flowchart TD
    Q["Question"] --> A["Anonymise"]
    A --> S{"Out of scope or<br>simple and short?"}
    S -->|"Yes: AQI now, forecast,<br>purifier, greeting"| FAST["Fast path: no AI"]
    S -->|No| H{"Health or<br>family member?"}
    H -->|Yes| GQ["Router: Groq small model"]
    H -->|No| GQ
    GQ -->|valid JSON| PLAN["Intent plan"]
    GQ -->|invalid twice / down| KW["Keyword fallback"] --> PLAN
    PLAN --> EXE["Execute tools + compute"]
    FAST --> EXE
    EXE --> R{"Health-related?"}
    R -->|Yes| G1["Groq only"]
    R -->|No| G2["Groq -> Gemini -> OpenRouter :free"]
    G1 -->|fails| TPL["Template answer"]
    G2 -->|all fail| TPL
    G1 --> OUT["Checked answer"]
    G2 --> OUT
    TPL --> OUT
```

A provider is skipped **before** it reaches its free-tier limit (quota tracker), and removed
for a few minutes after repeated 429/5xx errors (circuit breaker). Limits and model IDs live in
`backend/app/llm/providers.yaml`, not in code.

| Task | Order |
|---|---|
| Intent classification | Groq `openai/gpt-oss-20b` → keyword fallback |
| General answers | Groq `qwen/qwen3.8-27b` → Gemini `gemini-3.5-flash-lite` → OpenRouter `google/gemma-4-31b-it:free` → template |
| Health-related answers and plan explanations | Groq only → template (never Gemini or OpenRouter) |

Chat intents: `aqi_now`, `forecast`, `activity_timing`, `mask_advice`, `school_office`,
`indoor_tips`, `impact_choice`, `health_concern`, `member_info`, `explain_why`, `purifier`,
`greeting`, `general`, `out_of_scope`.

### 7.5 Data model

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : has
    AUTH_USERS ||--o| FAMILIES : owns
    FAMILIES ||--o{ MEMBERS : contains
    MEMBERS ||--o| MEMBER_HEALTH : "has (encrypted)"
    FAMILIES ||--o{ ACTIONS : logs
    AUTH_USERS ||--o{ CHAT_MESSAGES : "today only"
    MEMBERS ||--o{ PLAN_STORIES : "AI explanations"
    AUTH_USERS ||--o{ STORY_USAGE : "daily AI cap"

    PROFILES {
        uuid user_id PK
        text home_label
        text home_grid_cell "~11 km cell, never exact"
        text language "en | hi"
        text consent_version
        timestamptz health_consent_at
    }
    MEMBERS {
        uuid id PK
        uuid family_id FK
        text nickname
        text age_band "0_5 ... 60_plus"
        text commute_mode
        int commute_minutes
        int outdoor_minutes
        text mask_type
        jsonb routine
        real purifier_cadr_m3h
    }
    MEMBER_HEALTH {
        uuid member_id PK
        bytea conditions_enc "Fernet"
    }
    ACTIONS {
        uuid id PK
        uuid member_id
        text option
        date local_date
    }
    CHAT_MESSAGES {
        uuid id PK
        uuid user_id FK
        text role
        bytea body_enc "Fernet"
    }
    PLAN_STORIES {
        uuid member_id FK
        date day
        text plan_hash
        bytea story_enc "Fernet"
    }
    CACHE {
        text key PK
        jsonb value
        timestamptz expires_at
    }
    LLM_USAGE {
        text model
        date day
        int requests
        int tokens
    }
```

Migrations: `backend/app/db/migrations/0001`–`0006`. Health fields are encrypted in the app
before storage and kept apart from names. Row Level Security is on for every table, and
browser roles have no direct table access: all access goes through the backend.

### 7.6 Deployment pipeline

```mermaid
flowchart LR
    DEV["Feature branch"] --> PC["pre-commit: ruff, prettier,<br>eslint, gitleaks"]
    PC --> PR["Pull request"]
    PR --> CI["GitHub Actions CI:<br>backend lint, types, tests, audit<br>frontend lint, types, tests, build,<br>size + secret checks, e2e<br>secret scan"]
    PR --> PREV["Vercel preview"]
    CI -->|all green| MAIN["Merge to main"]
    MAIN --> RENDER["Render: build + /health check<br>(vaayora-api, Singapore)"]
    MAIN --> VERCEL["Vercel production<br>(vaayora.vercel.app)"]
    CRON["GitHub Actions cron<br>08:00 IST"] -->|X-Job-Token| DAILY["POST /internal/daily:<br>clear expired data,<br>keep Supabase active"]
    RENDER --> DAILY
```

## 8. Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, httpx (async), asyncpg |
| AI gateway | Own small OpenAI-style client on httpx, quota tracker, circuit breaker, privacy filter, provider routing (no LiteLLM) |
| AI providers | Groq, Google Gemini, OpenRouter `:free` (free tiers only) |
| Database and auth | Supabase Postgres (Session pooler) + Supabase Auth, Row Level Security |
| Encryption | Fernet (`cryptography`) for health fields, chat and AI explanations |
| Cache | Postgres cache table with an in-memory tier in front |
| Frontend | React 19, TypeScript (strict), Vite, Tailwind CSS v4 (design tokens), React Query |
| Charts and maps | Recharts; MapLibre GL + OpenFreeMap tiles (lazy-loaded) |
| i18n | English + Hindi JSON message files |
| Tests | pytest + respx; Vitest + Testing Library + MSW + vitest-axe; Playwright + axe |
| Quality | ruff, mypy `--strict`, pip-audit, ESLint, Prettier, gitleaks, pre-commit |
| Hosting | Render (backend, free), Vercel (frontend, free), GitHub Actions (CI + daily job) |

## 9. Project structure

```
backend/
  app/
    main.py              app factory: CORS, security headers, rate limits, errors, routers
    config.py            settings from environment (pydantic-settings)
    api/                 one router per resource: aqi, geo, me, members, plans, impact, chat, internal
    orchestrator/        chat pipeline: keywords, router, executor, validator, responder,
                         formatter, templates, story (plan explanations), prompts/*.md
    llm/                 client, gateway, providers.yaml, quota, circuit breaker, privacy
    tools/               Open-Meteo, OpenAQ, geocoding, Supabase admin (external I/O only)
    compute/             pure functions: aqi, risk, exposure, daily_plan, routine, impact,
                         purifier, area, grid, advice, factors (every number + source)
    models/              Pydantic models: air, family, plan, chat, story
    db/                  asyncpg repositories, maintenance, SQL migrations
  tests/                 593 tests, mirrors app/
frontend/
  src/
    pages/               Dashboard, Family, MemberPlan, Chat, Impact, Settings, Onboarding,
                         Login, ResetPassword, NotFound
    components/          air, plan, family, chat, impact, layout, ui
    i18n/                en.json, hi.json
    lib/                 api.ts (only place that calls fetch), generated api-types.ts, geo, location
    styles/index.css     design tokens (Tailwind v4 @theme)
  e2e/                   Playwright journeys (guest, account, personal plan, keyboard)
  vercel.json            CSP, security headers, SPA rewrites, caching
scripts/
  check_env.py           shows which keys are set, never their values
  deploy/                Render / Vercel / GitHub helpers (print names only)
docs/                    PLAN, IMPLEMENTATION_PLAN, WORKFLOW, PROGRESS, LAUNCH
.github/workflows/       ci.yml, daily.yml
render.yaml              Render service settings
```

## 10. The dataset

Vaayora does not ship a static dataset. It works on **live public data**, fetched on demand and
cached per ~11 km grid cell:

| Source | What we use | Key | Licence |
|---|---|---|---|
| **Open-Meteo Air Quality API** | Hourly PM2.5, PM10, NO₂, SO₂, CO, O₃ (µg/m³), past 24 h + 5-day forecast, for any point | none | CC BY 4.0 |
| **Open-Meteo Weather API** | Wind speed and direction, boundary layer height, temperature, humidity | none | CC BY 4.0 |
| **OpenAQ v3** | Ground monitors incl. CPCB stations: latest PM2.5/PM10 within 25 km, ≥ 16 of 24 hours, reported in the last 3 h | free key | CC BY 4.0 (data from CPCB) |
| **Open-Meteo Geocoding + OSM Nominatim** | Place search and "Near <town>" names | none | CC BY 4.0 / ODbL |
| **OpenFreeMap** | Vector map tiles for the air map | none | OSM data, ODbL |
| **Reference factors** | Breathing rates (US EPA Exposure Factors Handbook 2011), CO₂ per km (India GHG Platform, ARAI, IPCC), mask filtration credits, purifier air-change targets | static, in `compute/factors.py` | cited per value |

**Data handling rules**

- Ground station (measured) is preferred when its PM data is ≤ 3 h old; otherwise the Open-Meteo
  model value is used, and the UI says which.
- Values above physical limits (sensor glitches such as 999) count as missing.
- Every value carries `source` and `observed_at`; older than 2 h → shown as stale.
- Cache: AQI 30–60 min per grid cell; map 30–60 min; when the upstream fails, the last good
  value is served with its age.

## 11. The forecasting models

Vaayora does **not** train its own forecasting model. Building a reliable pollution forecast
needs emission inventories and atmospheric chemistry that no free tier can host. Instead it
uses established, published models and adds its own **decision logic** on top:

| Layer | Model | Role |
|---|---|---|
| **Pollution forecast** | **CAMS** (Copernicus Atmosphere Monitoring Service) global atmospheric composition forecast, via Open-Meteo | Hourly pollutant concentrations for 5 days |
| **Weather forecast** | Open-Meteo weather models | Wind, mixing layer height for the "why today" note and the map's wind |
| **AQI on the Indian scale** | CPCB National AQI (2014), implemented in `compute/aqi.py` | The official "AQI now" uses 24-h averages |
| **Hourly AQI estimate** | Each hour's concentrations on the CPCB scale | Shows the daily cycle (e.g. 162 at 4 pm vs 399 at 10 pm) that 24-h averages flatten; used for the chart and the best window |
| **Personal risk** | Rule-based: CPCB category × sensitivity group | Per member, per hour |
| **Exposure** | Inhaled-dose model (PM2.5 × breathing rate × time × mask) | Polluted air avoided by the plan |
| **Purifier** | Well-mixed room decay model (CADR / room volume) | Time to clean a room |

Forecast days 1–3 are shown hour by hour; days 4–5 only by category, because they are less
reliable. CAMS has a resolution of ~44 km and tends to understate winter smog, so measured
station data takes priority whenever it is fresh.

## 12. REST API reference

Base URL: `https://vaayora-api.onrender.com` (local: `http://localhost:8000`). JSON in and out.
Signed-in routes need `Authorization: Bearer <Supabase access token>`. Errors look like
`{"error": {"code": "...", "message": "..."}}`. Structured routes return codes and numbers; the
frontend translates them. Interactive docs: `http://localhost:8000/docs` when
`APP_ENV=development` (hidden in production).

| Method and path | Auth | What it does | Rate limit |
|---|---|---|---|
| `GET /health` | – | Light status check, no database (used to wake the server) | – |
| `GET /geo/search?q=` | – | Place search (India) | 30/min/IP |
| `GET /geo/reverse?lat=&lon=` | – | "Near <town>" name for a grid cell | 30/min/IP |
| `GET /aqi/current?lat=&lon=` | – | AQI now: value, category, main pollutant, pollutants, source, station, time, stale flag | 60/min/IP |
| `GET /aqi/forecast?lat=&lon=` | – | Hourly forecast with CPCB estimate, cleanest window, weather | 60/min/IP |
| `GET /aqi/map?lat=&lon=` | – | 5 × 5 grid for 72 h, worst/cleanest square per hour, wind, monitors (India only) | 10/min/IP |
| `GET /purifier?room_m2=&cadr_m3h=` | – | Time to clean a room | 60/min/IP |
| `POST /chat` | optional | Chat answer: text, chart spec, sources (`language`: `en` or `hi`) | 10/h guest, 30/h user |
| `GET /chat/history`, `DELETE /chat/history` | user | Today's chat history | 120/min |
| `GET /me`, `PUT /me/consent`, `PUT /me/settings` | user | Account, consent (incl. health), home area, language, AI explanations on/off | 120/min |
| `DELETE /me` | user | Delete the account and all data (password re-check first) | 120/min |
| `GET /members`, `POST /members` | user | List / add family members | 120/min |
| `GET /members/{id}`, `PATCH /members/{id}`, `DELETE /members/{id}` | user | One member | 120/min |
| `GET /plans?day=today\|tomorrow` | user | Daily plan for every member | 120/min |
| `GET /plans/{member_id}` | user | Full plan: usual day, 5-day outlook, hourly risk | 120/min |
| `GET /plans/{member_id}/story` | user | AI explanation of the plan (Groq only, checked, cached for the day) | 120/h, daily AI cap |
| `GET /impact/options`, `POST /impact/actions`, `GET /impact/summary` | user | Low-emission options, log an action, monthly totals | 120/min |
| `POST /internal/daily` | job token | Daily cleanup (hidden; 404 without the right `X-Job-Token`) | – |

Example:

```bash
curl "https://vaayora-api.onrender.com/aqi/current?lat=28.61&lon=77.21"
```

```json
{
  "aqi": 327,
  "category": "very_poor",
  "dominant_pollutant": "pm2_5",
  "source": "openaq",
  "station_name": "ITO, New Delhi - CPCB",
  "station_distance_km": 2.5,
  "observed_at": "2026-11-29T10:00:00Z",
  "is_stale": false
}
```

The frontend's TypeScript types are generated from the backend's OpenAPI schema
(`npm run gen:api`), so the two never drift apart.

## 13. Prerequisites

- Python **3.12** (via [uv](https://docs.astral.sh/uv/))
- Node.js **22.22+** and npm
- A free **Supabase** project (Postgres + Auth)
- Free API keys: **Groq**, **Google AI Studio (Gemini)**, **OpenAQ**; optional **OpenRouter**
- Docker (optional, for a throwaway Postgres to run database tests)
- For deploying: Render, Vercel and GitHub accounts (all free)

## 14. Setup and installation

```bash
git clone https://github.com/Senthil-Riddhish/vaayora.git
cd vaayora

# 1. Keys: copy the example and fill it in (never commit the real file)
cp .env.example .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
#   -> paste as HEALTH_DATA_ENCRYPTION_KEY
python3 scripts/check_env.py        # lists which keys are set, never their values

# 2. Backend
cd backend
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt -r requirements-dev.txt
python -m app.db.migrate --dry-run  # list pending database migrations
python -m app.db.migrate            # apply them to Supabase

# 3. Frontend
cd ../frontend
npm install
```

Frontend settings go in `frontend/.env.local`:

| Name | What |
|---|---|
| `VITE_API_BASE_URL` | Backend address, e.g. `http://localhost:8000` |
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Supabase **anon** key: the only key that may reach the browser |
| `VITE_PRIVACY_CONTACT_EMAIL` | Optional: shown as "Questions about your data" |

`DATABASE_URL` must be the Supabase **Session pooler** string (`*.pooler.supabase.com:5432`);
the direct host is IPv6-only on the free plan.

## 15. Running locally

```bash
# terminal 1: API on http://localhost:8000 (docs at /docs with APP_ENV=development)
cd backend && source .venv/bin/activate
uvicorn app.main:app --reload --port 8000

# terminal 2: web app on http://localhost:5173
cd frontend
npm run dev
```

Without any AI key the app still runs: chat uses template answers. Without a database, AQI
features work with an in-memory cache; family features need Supabase.

## 16. Build and deploy

```bash
cd frontend && npm run build      # production bundle in dist/
npm run check:size                # first download within 200 KiB gzip (now ~148 KiB)
npm run check:bundle              # no secret keys in the built files
```

Production runs on free tiers. Full runbook: [`docs/LAUNCH.md`](docs/LAUNCH.md).

| Part | Where | How |
|---|---|---|
| API | Render free web service `vaayora-api` (Singapore) | `render.yaml`; auto-deploys on merge to `main`; health check `/health` |
| Web app | Vercel `vaayora` (root `frontend/`) | `frontend/vercel.json`; auto-deploys on merge; previews for every PR |
| Database + auth | Supabase free project | SQL migrations via `python -m app.db.migrate` |
| Daily job | GitHub Actions cron, 08:00 IST | `.github/workflows/daily.yml` calls `POST /internal/daily` |
| Secrets | `scripts/deploy/` | Sent from local env files straight to Render/Vercel/GitHub; only names are printed |

## 17. Testing

| Suite | Tool | Count | What it covers |
|---|---|---|---|
| Backend unit + integration | pytest, respx, real Postgres for DB tests | **593**, 97 % coverage | Every compute rule, tools with mocked HTTP, AI gateway (quota, breaker, privacy, routing), orchestrator, number guard, API routes, auth, RLS, encryption, delete-everything |
| Frontend unit + component | Vitest, Testing Library, MSW, vitest-axe | **225** | Pages and components in English and Hindi, form validation, error states, accessibility (axe) |
| End-to-end | Playwright + axe | **26** | Guest, account, personal plan and keyboard-only journeys on desktop and a 320 px phone, English and Hindi |

```bash
# backend
cd backend
pytest -q --cov=app            # DB tests need TEST_DATABASE_URL (throwaway Postgres)
ruff check . && ruff format --check .
mypy --strict app/
pip-audit -r requirements.txt

# frontend
cd frontend
npm run lint && npm run typecheck
npm test -- --run
npm run build && npm run check:size && npm run check:bundle
npm run e2e
```

Unit tests never call real services: HTTP is mocked with respx (backend) and MSW (frontend),
and unmocked network calls fail the test. Playwright fakes Supabase and the API, so no accounts
are needed. CI runs all of this, plus a gitleaks secret scan, on every pull request.

## 18. Documentation

| Document | What |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | Product plan: problem, users, features, as built |
| [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) | Build plan and design decisions per phase |
| [`docs/WORKFLOW.md`](docs/WORKFLOW.md) | How we work: plan → approve → test → build → review gates |
| [`docs/PROGRESS.md`](docs/PROGRESS.md) | Build tracker and decisions log |
| [`docs/LAUNCH.md`](docs/LAUNCH.md) | Hosting runbook |
| [`docs/FRONTEND_PLAN.md`](docs/FRONTEND_PLAN.md) | UI and design-system plan |
| `backend/app/compute/factors.py` | Every number used in plans, with its source |
| `backend/app/llm/providers.yaml` | AI models, routing order and free-tier limits |
| `backend/app/orchestrator/prompts/` | The AI prompts, as files |

## 19. Roles and access

| Role | Who | Can |
|---|---|---|
| **Guest** | Anyone, no account | Air now, forecast, map, purifier calculator, chat (10 messages/hour). Nothing is stored |
| **Family owner** | Signed-in user (Supabase email + password, confirmed email) | Everything above, plus their own family, members, plans, impact log, today's chat history, settings, delete everything. Sees **only their own family** |
| **Family member** | A profile managed by the owner, no login | – |
| **Daily job** | GitHub Actions with a secret token | Only `POST /internal/daily` (cleanup) |
| **Operator** | Project owner | Supabase, Render and Vercel dashboards; migrations |

Access is enforced twice: the backend checks the Supabase JWT and scopes every query to the
owner's family, and Row Level Security in Postgres blocks other rows even if a query were
wrong. Browser roles (`anon`, `authenticated`) have no direct access to family tables.

## 20. Security and compliance

**Secrets**

- Only in `.env` (git-ignored), set on Render/Vercel/GitHub by scripts that never print values.
- Only the Supabase **anon** key reaches the browser; a build check fails if any other key
  appears in the bundle. gitleaks scans every commit and pull request.

**Health data and privacy (DPDP Act 2023 aware)**

- Health conditions are **optional**, need **explicit consent**, and are **encrypted** in the
  app (Fernet) before storage, apart from names.
- Before any cloud AI call, names become "member A", ages become bands ("60+"), places become
  grid cells; addresses, PIN codes, phone numbers and emails are masked.
- Health prompts go **only to Groq**; never to Gemini or OpenRouter. If Groq is unavailable,
  answers come from templates.
- Locations are stored only as an ~11 km grid cell; exact GPS is never stored, logged or sent.
- Chat history keeps today only (encrypted) and is deleted within 48 h; AI explanations too.
- `DELETE /me` wipes all of a user's data after a password re-check.
- Every plan and health answer says it is general guidance, **not medical advice**, with when to
  see a doctor. No diagnosis or clinical prediction.

**Application security**

- Supabase JWT verification on every signed-in route; RLS on every table.
- Rate limits per IP and per user; app-wide caps protect shared free-tier quotas.
- Strict CORS (only the production origin), security headers (HSTS, `nosniff`,
  `frame-ancestors 'none'`, Referrer-Policy, Permissions-Policy) and a strict
  Content-Security-Policy on the web app.
- Pydantic validation on every request and every AI JSON output; parameterised SQL only.
- Sign-in, sign-up and password reset never reveal whether an email has an account.
- AI answers checked: unknown numbers, banned topics (diagnosis, medicines, "safe" promises),
  language, and contradiction of the code's decisions.
- Dependencies pinned and audited (`pip-audit`, `npm audit`); `mypy --strict`.

## 21. Focus areas: how Vaayora delivers

| Focus area | Evidence |
|---|---|
| **Problem statement alignment** | Built for one persona (families in smog-hit Indian cities): per-member, per-hour plans; CPCB scale and health statements; Hindi; works on cheap phones; school, mask and purifier questions families actually ask; low-emission choices with real CO₂ savings |
| **Security** | Health data encrypted, consented, anonymised and sent to one vetted provider only; RLS + backend checks; secrets never in code or logs; strict CSP, CORS and rate limits; no-account-probing auth; delete-everything (see §20) |
| **Code quality** | Clear layers with no upward imports; pure compute functions; typed end to end; generated API types; config and prompts outside code; every factor sourced in one file; ruff, ESLint, Prettier, pre-commit |
| **Testing** | 844 automated tests: 593 backend (97 % coverage), 225 frontend, 26 end-to-end; mocked network; real Postgres for DB tests; axe in unit and e2e tests; CI gate on every PR |
| **Efficiency** | ≤ 2 AI calls per message, 0 for common questions; cache per grid cell (one Open-Meteo call serves a whole map); parallel fetches; quota tracker and circuit breaker; first download ~148 KiB gzip with map and charts lazy-loaded; runs fully on free tiers |
| **Accessibility** | WCAG 2.2 AA: AQI as number + word + icon (never colour alone), contrast ≥ 4.5:1, keyboard paths tested end to end, visible focus, 44 px targets, `aria-live` chat, table view and text summary for every chart and the map, reduced-motion support, 320 px and 200 % zoom, English + Hindi with `<html lang>` |

## 22. Assumptions

- **Users and region:** families in Indian cities; coverage is India only (the map and the
  CPCB scale are India-specific). AQI follows CPCB National AQI (2014).
- **Forecast quality:** CAMS is a ~44 km global model and tends to understate winter smog, so
  fresh station data (≤ 3 h) is preferred, hourly values are labelled as estimates, and days
  4–5 are shown by category only.
- **Health input:** conditions are self-reported by the family; Vaayora does not verify or
  diagnose. Sensitivity groups follow CPCB health statements and WHO guidance.
- **Exposure and impact numbers** are estimates ("about"): typical breathing rates, typical
  door-to-door speeds for distance, published average emission factors, and a well-mixed room
  for purifiers.
- **Indoor time** at school or office counts as indoors and is not added to exposure.
- **Free tiers:** provider limits change often, so they live in config; the app degrades to
  templates rather than failing. The free server sleeps after 15 minutes idle.
- **Family members** do not have their own logins; the family owner manages their profiles.
- **Connectivity:** an internet connection is needed for live data; cached values are shown
  with their age when an upstream source fails.

## 23. Copyright and licence

Copyright © 2026 Riddhishwar S. All rights reserved.

This source code is shared for review and evaluation. No licence is granted to copy, modify or
redistribute it without written permission from the author.

Third-party data and services keep their own terms:

- Open-Meteo data (incl. CAMS / Copernicus): CC BY 4.0
- OpenAQ data: CC BY 4.0, originally from CPCB
- Map data © OpenStreetMap contributors (ODbL), tiles by OpenFreeMap
- Emission and exposure factors: cited per value in `backend/app/compute/factors.py`

Vaayora gives general guidance about air quality. It is **not medical advice**; see a doctor
if you or a family member feel unwell.
