# PLAN.md — Vaayora product plan (as built, 2026-11-28)

Vaayora (Hindi: वायोरा) is a free web assistant that helps families in Indian cities get through
winter smog. This file says what the product is for and what it does today. How it is built:
`IMPLEMENTATION_PLAN.md`. Progress: `PROGRESS.md`.

## 1. The problem

Every winter, AQI in Delhi NCR and other north Indian cities stays "Poor" to "Severe" for weeks.
Families see the number but not what to do about it: can the children play outside, when should
grandfather walk, which mask, should the windows be open, does taking the metro help? The
answer differs per person (a child with asthma vs a healthy adult) and per hour (smog is often
worst in the late evening and early morning, when the air is still).

## 2. Who it is for

- **Parents and caregivers** planning for children and older relatives.
- **People with breathing or heart conditions**, who need stricter advice.
- **Anyone checking the air**, without an account.

Language: English and Hindi throughout, switchable on every page. Works on low-end phones
(320 px wide, small first download) and with keyboard and screen readers.

## 3. What it does today

| Area | For | What |
|---|---|---|
| Air now | Everyone | AQI by the Indian CPCB method, category word + icon, main pollutant, pollutant levels, weather, a "why today" note (low wind, shallow mixing layer). Source and time on every value; marked stale after 2 h |
| Forecast | Everyone | 72 hours as chart and table, best 2-hour window for going out, today and tomorrow. Hourly values are estimates on the CPCB scale; the official AQI uses 24 h averages |
| Place | Everyone | Search a place or use GPS; shown as a place name ("Near Noida"). Stored only as a grid cell of about 11 km |
| Family | Signed in | Each person: nickname, age group, optional health conditions (consent, encrypted), travel mode and time, minutes outdoors, usual mask |
| Daily plan | Signed in | Per person, today or tomorrow: risk for the day and per hour, go out or not, best and worst hours, mask advice (no mask for children under 6, with time outside kept short; a well-fitted child-size N95 for ages 6–12 on high-risk days), school/office notes, home tips (windows, purifier), one lower-emission travel option, exposure avoided by following the plan |
| Impact | Signed in (calculator public) | Low-emission options with CO₂ and PM saved, "mark as done" and a monthly total, purifier time-to-clean calculator |
| Chat | Everyone (history when signed in) | Questions such as "Can Dad walk this evening?" answered from computed facts with their source; today's history saved to the account and deleted the next day (within 48 h at the latest) |
| Account | Signed in | Consent screen, settings, delete everything (password required) |

All plans are rule-based. The rules follow CPCB categories and WHO/CPCB sensitive-group
guidance. Higher sensitivity: children under 13, adults over 60, and people with asthma, COPD,
heart disease or pregnancy. Raised sensitivity: teenagers 13–17 and people with allergies.

## 4. How the AI is used

- **Only in chat, and only for wording.** Code answers the question first (AQI, risk, best
  time); the AI turns those facts into sentences. A check rejects answers with numbers that were
  not in the facts. The "not medical advice" line is added to every health or family answer
  (and every plan carries it).
- **At most 2 AI calls per message** (understand the question, write the answer). Common
  questions match keywords and use none.
- **Providers** (free tiers): Groq first, then Gemini, then OpenRouter `:free`, then fixed
  templates. Questions involving health go to **Groq only**, anonymised ("member A", "60+",
  an area instead of coordinates). Limits are set in `backend/app/llm/providers.yaml`.
- The app works fully when every AI provider is down.

## 5. Data sources

| Source | Use |
|---|---|
| Open-Meteo Air Quality + Weather | Current values and hourly forecast (no key) |
| OpenAQ v3 | Ground stations, including CPCB monitors |
| Open-Meteo geocoding, OpenStreetMap Nominatim | Place search and place names |
| Emission factors (ARAI, India GHG Platform, IPCC) | Impact cards (static file in `compute/`) |

AQI responses are cached per grid cell in Postgres for 30–60 minutes.

## 6. Privacy and safety

- Health conditions are optional, need explicit consent, are encrypted in the app and are
  stored apart from names. Turning health details off deletes them.
- Exact coordinates are never stored or logged, and never sent to outside services: the browser
  sends GPS to our own backend, which reduces it to a grid cell straight away.
- Chat history: today only, encrypted, deleted the next day (within 48 h at the latest).
- No diagnosis or clinical prediction. Every health-related answer says it is not medical
  advice and when to see a doctor.
- India's DPDP Act 2023: consent screen, collect only what features need, delete everything
  from Settings.

## 7. What is next

| Next | What |
|---|---|
| Personalised plans (prototype phase P7) | Each person's usual day (walk, school, office, travel times), home purifier, two optional yes/no health questions, a redesigned plan page (summary, 24-hour timeline, action cards, 5-day outlook), and AI-written explanations (Groq only, anonymised, checked, rule-based fallback). Plan: `IMPLEMENTATION_PLAN.md` §11f |
| Sources (RAG), build step 8 | WHO 2021 guidelines, CPCB advisories, GRAP, mask and purifier guides, quoted in chat |
| Check-ins, build step 9 | Optional symptom check-ins and personal trends (no diagnosis) |
| Launch, build step 10 | Render (backend) + Vercel (frontend), daily GitHub Actions job (AQI snapshot, clean-ups, keeps Supabase awake), security headers |

Later ideas: cleanest-air walking route, ventilation window, GRAP stage card, emergency info
(112 / 108), community dashboard, citizen reports, WhatsApp bot, stubble-fire "why today" map.
