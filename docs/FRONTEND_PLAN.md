# FRONTEND_PLAN.md — Screens, navigation & layout

**Status: DRAFT — awaiting approval** (part of `docs/IMPLEMENTATION_PLAN.md`; no code until "PROCEED").
Design source: `frontend/DESIGN-airbnb.md` (used exactly as written). Desktop-first, responsive
down to 320 px. English by default; every label below also exists in Hindi.

Sketches are wireframes (layout and content), not final visuals. Sizes/tokens refer to the design file.
Emojis in the sketches stand for **line icons** (lucide); the real UI uses no emojis.

**Quality bar:** the UI must look classy, clean and proper — it follows `DESIGN-airbnb.md` and the
UI principles in `frontend/CLAUDE.md` (restraint, hierarchy, consistency, alignment, readability,
feedback, calm motion, polish). Every phase that touches UI ends with a visual review at
320 / 768 / 1280 / 1440 px before it is called done.

---

## 1. Visual language (from DESIGN-airbnb.md)

| Element | How it is used here |
|---|---|
| Canvas | White page, ink `#222222` text, max content width 1280 px, 64 px between page sections |
| Accent (Rausch `#ff385c`) | Primary buttons, search orb, active chat send button. Used sparingly (1–2 per screen) |
| AQI colours | CPCB category colours (Good → Severe) used **only** on AQI data, always with the category word + icon |
| Type | Inter (design's substitute for Cereal) for English; Noto Sans Devanagari for Hindi |
| Big number | The design's `rating-display` (64 px / 700) is used for the **AQI number** — the one loud moment per page |
| Cards | 14 px radius, 1 px hairline, single shadow tier on hover; 16 px gaps in grids |
| Buttons | 48 px tall, 8 px radius; pills (`rounded.full`) for search and chips |
| Inputs | 56 px tall, label above, 2 px ink border on focus |

---

## 2. Navigation bar (top bar)

Desktop (≥ 1128 px), 80 px tall, white, 1 px bottom hairline:

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ ◉ Vaayora            Dashboard   Family   Chat   Impact     📍 New Delhi ▾  English|हिन्दी  ☰ (A) │
│                      ‾‾‾‾‾‾‾‾‾                                                       │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

| Zone | Contents |
|---|---|
| Left | Logo mark + **Vaayora** (वायोरा in Hindi) → links to Dashboard. The stacked logo is too tall for an 80 px bar, so the bar uses the **mark only** (from `LogoImage.png`) + "Vaayora" as text; the mark is also the favicon. The full stacked logo appears on Landing and Login |
| Centre (4 sections) | **Dashboard** · **Family** · **Chat** · **Impact** — each with a small line icon; active = ink text + 2 px underline, inactive = muted grey (design `product-tab`) |
| Right | **Location pill** (current place, opens search) · **Language selector** `English | हिन्दी` · **Account menu** (circle with initial) → Settings, Privacy & consent, Sign out |

Hindi labels: डैशबोर्ड · परिवार · सहायक (Chat) · प्रभाव (Impact) · सेटिंग्स · साइन आउट.

Tablet (744–1128 px): same, location pill shrinks to an icon.
Mobile (< 744 px): logo · language selector · hamburger → sheet with the 4 sections, location, account.

Signed-out top bar (Landing, Login): logo · language selector · **Sign in** button (Rausch).

Footer (all signed-in pages, design `footer-light`): data sources & last update ·
"Not medical advice" · Privacy · About. Legal band: © line + language.

---

## 3. Page map & flow

```
 (not signed in)                          (signed in)
 /            Landing ──Sign in──► /login ──first time──► /onboarding (3 steps) ──► /dashboard
                                         └─returning──────────────────────────────► /dashboard
 /dashboard ◄──► /family ──► /family/:id (member plan)
     ▲               ▲
     └── /chat ◄─────┴── "Ask about this" buttons     /impact     /settings     * (404)
```

| # | Route | Page | Purpose |
|---|---|---|---|
| 1 | `/` | Landing (signed out) | First impression: live AQI for the visitor's city + what the app does + Sign in |
| 2 | `/login` | Sign in / Sign up | Email + password |
| 3 | `/onboarding` | Onboarding | Consent → home location → add family members |
| 4 | `/dashboard` | Dashboard | Today's air + forecast + everyone's plan at a glance |
| 5 | `/family` | Family | Manage members |
| 6 | `/family/:id` | Member plan | One person's full day plan with hourly risk |
| 7 | `/chat` | Chat | Ask questions in English or Hindi |
| 8 | `/impact` | Impact | Low-emission choices and what they save |
| 9 | `/settings` | Settings | Location, language, privacy, delete account |
| 10 | `*` | Not found | Way back home |

Signed-in users opening `/` go straight to `/dashboard`.

---

## 4. Page designs

> **Updated 2026-11-27:** the separate Landing page is replaced by the **public Dashboard as the
> home page (`/`)**. The welcome content below becomes a one-line **welcome strip** at the top of
> the Dashboard for signed-out visitors. Family and Impact show a **sign-in prompt** to guests;
> Chat allows general air questions to guests (P5). See `IMPLEMENTATION_PLAN.md` §4 and §11a.

### 4.1 Landing (`/`, signed out) — superseded by the welcome strip on the public Dashboard

Goal: be useful in 5 seconds (show today's air) and explain the value, then ask to sign in.

```
┌ top bar: logo ............................................. English|हिन्दी   [ Sign in ] ┐
│                                                                                          │
│   Breathe smarter this winter.                                    ┌────────────────────┐ │
│   A daily air plan for every member of your family.               │ New Delhi · now    │ │
│                                                                   │                    │ │
│   ┌──────────────────────────────────────────────┐                │   312              │ │
│   │ Where?  Search your city          │ ( 🔍 )   │  ← search pill │   ▲ Very Poor      │ │
│   └──────────────────────────────────────────────┘    + orb       │ PM2.5 186 µg/m³    │ │
│   or  📍 Use my location                                          │ Open-Meteo · 10:00 │ │
│                                                                   └────────────────────┘ │
│                                                                                          │
│   ── How it helps ─────────────────────────────────────────────────────────────────────  │
│   [ 👪 Plan per person ]   [ ⏱ Best time outside ]   [ 😷 Mask & school advice ]   [ 🌱 Impact ] │
│     icon + 2 lines each, card grid 4-up                                                  │
│                                                                                          │
│   [ Get your family plan → ]  (Rausch primary button)                                    │
│                                                                                          │
│ footer: data sources · not medical advice · privacy                                     │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

- AQI preview uses the city from search/GPS, default Delhi. No personal data, no login needed.
- Uses the public, rate-limited `GET /aqi/current` and `GET /geo/search` (confirmed, §6).

### 4.2 Sign in / Sign up (`/login`)

```
┌ top bar (signed out) ───────────────────────────────────────────────────────────┐
│                         ┌──────────────────────────────┐                        │
│                         │  Welcome to Vaayora           │  (centred card, 440 px)│
│                         │  [ Sign in | Create account ] │  ← pill tabs           │
│                         │  Email      [______________]  │                        │
│                         │  Password   [______________]  │                        │
│                         │  [        Continue        ]   │  ← Rausch, full width  │
│                         │  Forgot password?             │                        │
│                         │  We never share your data. Privacy →                   │
│                         └──────────────────────────────┘                        │
└─────────────────────────────────────────────────────────────────────────────────┘
```
States: field errors under each input (error red `#c13515` + text), loading on button,
"check your email" message after sign-up if confirmation is on.

### 4.3 Onboarding (`/onboarding`) — 3 steps, progress bar at top

```
Step 1 of 3 ▰▱▱   Your privacy
  What we store, why, and that health info is optional and encrypted.
  ☐ I agree to store my family's profile to get personal advice   (required)
  ☐ I agree to store health conditions (optional — e.g. asthma)    (optional)
  [ Continue ]

Step 2 of 3 ▰▰▱   Where do you live?
  [ 📍 Use my location ]   or   [ Search city ______ (🔍) ]
  Map-free: shows "New Delhi, Delhi" + current AQI chip as confirmation
  We store only an approximate area (~10 km), never your exact address.
  [ Back ]  [ Continue ]

Step 3 of 3 ▰▰▰   Who is in your family?
  [ + Add member ]  → opens Member form (see 4.5)
  Added: (A) Ravi · 30–59 · Car commuter     (B) Dad · 60+ · Asthma
  [ Back ]  [ Finish → Dashboard ]   (needs ≥ 1 member)
```

### 4.4 Dashboard (`/dashboard`) — the main panel after login

Layout: two columns on desktop (≈ 64 % / 32 %, like the design's listing + reservation rail).

```
┌ top bar ───────────────────────────────────────────────────────────────────────────────┐
│ Good morning · Wednesday, 26 Nov                                                        │
│ ┌──────────────────────────────────────────────────────────────────────────────┐       │
│ │ Where  New Delhi      │ When  Today ▾      │ Who  Whole family ▾      │ ( 🔍 )│ ← search pill (3 segments + orb)
│ └──────────────────────────────────────────────────────────────────────────────┘       │
│                                                                                         │
│ ┌─ AIR NOW (left, 64 %) ───────────────────────────┐  ┌─ TODAY'S ADVICE (right, 32 %) ┐ │
│ │  312                         ▲ Very Poor          │  │ Stay indoors after 7 pm       │ │
│ │  Indian AQI · main pollutant PM2.5 (186 µg/m³)    │  │ • N95 for anyone going out    │ │
│ │  Source: CPCB station Anand Vihar · 10:00 ·       │  │ • Best outdoor window 3–5 pm  │ │
│ │  updated 12 min ago     [stale badge if > 2 h]    │  │ • Run purifier, keep windows  │ │
│ │  Why today: low wind (4 km/h), shallow mixing     │  │   closed till noon            │ │
│ │  layer, nearby fires                              │  │ [ Ask the assistant → ]  ←Rausch│
│ └───────────────────────────────────────────────────┘  │ Not medical advice …          │ │
│                                                        └──────── sticky on scroll ─────┘ │
│ ┌─ NEXT 72 HOURS ──────────────────────────── [Chart | Table] ┐                          │
│ │  ▇▇▆▅▄▃▃▄▅▆▇█  bars coloured by category, best window shaded│                          │
│ │  "AQI stays Very Poor until Friday; best hours 3–5 pm."    │ ← text summary           │
│ └─────────────────────────────────────────────────────────────┘                          │
│                                                                                         │
│ ── Your family today ─────────────────────────────────────────── See all →             │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐   (4-up cards, design property-card) │
│ │ (A) Ravi │ │ (B) Dad  │ │ (C) Anu  │ │ (D) Maa  │                                    │
│ │ 30–59    │ │ 60+ ·🫁  │ │ child    │ │ 60+      │                                    │
│ │ ● Moderate risk│ ● High │ ● High    │ ● High    │   risk word + icon, not colour only │
│ │ 😷 N95   │ │ 🏠 Stay in│ │ 🏫 School ok,│ …     │                                    │
│ │ ⏱ 3–5 pm │ │ ⏱ 3–4 pm │ │ no outdoor PE│        │                                    │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘   click → member plan               │
│                                                                                         │
│ ── Pollutants & weather ──────────────────────────────────────────────────────────────  │
│ PM2.5 186 · PM10 290 · NO₂ 61 · SO₂ 12 · CO 1.9 · O₃ 18      Wind 4 km/h · 14 °C · BLH 320 m │
│                                                                                         │
│ ── Make a difference today ─────────────────────────────────────── See all →           │
│ [ 🚇 Metro instead of car: −2.1 kg CO₂ ]   [ 🏠 Work from home: −68 % exposure ]          │
│                                                                                         │
│ footer                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

- "Who" segment filters the advice card to one member; "When" switches Today / Tomorrow.
- Loading: skeletons in the same shapes. API down: last cached reading with its timestamp + stale badge.
- Mobile: single column — AQI → Advice → Family (1-up swipe) → Forecast → Pollutants → Impact.

### 4.5 Family (`/family`)

```
Your family (4)                                                   [ + Add member ] (Rausch)
┌────────────┐ ┌────────────┐ ┌────────────┐ ┌────────────┐
│ (A) Ravi   │ │ (B) Dad    │ │ (C) Anu    │ │ (D) Maa    │   cards, 4-up
│ 30–59      │ │ 60+        │ │ 6–12       │ │ 60+        │
│ 🚗 Car, 60 min out │ 🫁 Asthma (private) │ 🏫 School bus │ │
│ View plan → │ ⋯ Edit · Remove │ …                     │
└────────────┘ └────────────┘ └────────────┘ └────────────┘
```

Member form (modal, design scrim at 50 %):
| Field | Input |
|---|---|
| Nickname | text (e.g. "Dad") — no full name needed |
| Age band | chips: 0–5 · 6–12 · 13–17 · 18–59 · 60+ |
| Health conditions (optional, needs consent) | chips: Asthma · COPD · Heart · Pregnant · Allergies · None — 🔒 "Encrypted, never shared" |
| Daily routine | Commute mode (walk / cycle / bus / metro / car / two-wheeler / none) + minutes outdoors |
| Mask | none / cloth / surgical / N95 |
| Actions | [Cancel] (secondary)  [Save] (Rausch) |

Remove member → confirm dialog.

### 4.6 Member plan (`/family/:id`)

```
← Family      (B) Dad · 60+ · Asthma                         Today ▾   [ Ask about Dad → ]
┌─ Overall today ──────────────────────────┐  ┌─ Plan for today (sticky) ──────────────┐
│  High risk  ▲    (risk word + icon)      │  │ 😷 Mask: N95 if going out              │
│  Expected exposure if usual routine:     │  │ 🚶 Walk: 3–4 pm only, 20 min max        │
│  1,240 µg·h  → with plan: 410 µg·h (−67 %)│  │ 🏠 Indoors: windows shut till noon      │
└──────────────────────────────────────────┘  │ 💊 Keep inhaler handy (reminder)        │
┌─ Hourly risk for Dad ─────── [Chart|Table]┐  │ Why: PM2.5 high + asthma sensitivity   │
│  6am ▂▃▅▇█▇▅▃▂▃▅▇ 11pm   safe window shaded│  │ Not medical advice — see a doctor if   │
└──────────────────────────────────────────┘  │ breathing gets worse.                  │
                                              └────────────────────────────────────────┘
```

### 4.7 Chat (`/chat`)

```
┌ top bar ────────────────────────────────────────────────────────────────────────────────┐
│ ┌─ left rail (desktop) ─────┐ ┌─ conversation ──────────────────────────────────────────┐ │
│ │ Try asking:               │ │                                    Can I take Dad for a  │ │
│ │ • Is the air safe now?    │ │                                    walk this evening? 🟦 │ │
│ │ • Best time for a walk?   │ │ ◉ Best window for Dad is 3–4 pm (AQI ~210, Poor).        │ │
│ │ • Should Anu go to school?│ │   Avoid after 7 pm — AQI rises above 350.                │ │
│ │ • Which mask works?       │ │   [ mini hourly chart ]                                  │ │
│ │ • Metro or car today?     │ │   Source: Open-Meteo · 10:00 · Not medical advice …      │ │
│ │ (chips; click = send)     │ │                                                          │ │
│ │                           │ │ ◉ … typing                                               │ │
│ └───────────────────────────┘ │ ┌──────────────────────────────────────────────┐ (➤)    │ │
│                               │ │ Ask about air, masks, timings…               │ Rausch │ │
│                               │ └──────────────────────────────────────────────┘ send   │ │
│                               └──────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```
- Replies in the selected language (Hindi when हिन्दी is chosen), shown when complete with a typing indicator.
- Each assistant message: answer text, optional chart, sources + time, disclaimer for health topics,
  small tag if it was a template answer ("basic answer — assistant offline").
- Messages live in an `aria-live` region; Enter sends, Shift+Enter new line.
- Mobile: suggestion chips move above the input as a horizontal row.

### 4.8 Impact (`/impact`)

```
Your impact                                   This week: −6.3 kg CO₂ · −2,900 µg·h exposure avoided
                                                (summary strip, numbers from code)
Filter: [ All ] [ Travel ] [ Home ] [ Cooking ] [ Waste ]     ← pill chips
┌──────────────────────┐ ┌──────────────────────┐ ┌──────────────────────┐   cards, 3-up
│ 🚇 Take the metro    │ │ 🏠 Work from home    │ │ 🔥 Don't burn leaves │
│ instead of car (12 km)│ │ today               │ │                      │
│ −2.1 kg CO₂          │ │ −68 % exposure       │ │ −0.4 kg PM local     │
│ ≈ 1 tree's day of CO₂ │ │ for Ravi             │ │ ≈ …                  │
│ Source: ARAI factor  │ │                      │ │ Source: …            │
│ [ I did this ✓ ]     │ │ [ I did this ✓ ]     │ │ [ I did this ✓ ]     │
└──────────────────────┘ └──────────────────────┘ └──────────────────────┘
History: list of logged actions with date and savings.
```

### 4.9 Settings (`/settings`)

Sections stacked in one column (720 px):
1. **Home location** — current area + [Change] (search pill / GPS).
2. **Language** — English / हिन्दी (same as top bar).
3. **Privacy & consent** — what is stored; toggle health-data consent (turning off deletes health info).
4. **Account** — email, Sign out.
5. **Delete account** — red text button → dialog: type "DELETE" to confirm → wipes everything.

### 4.10 Not found (`*`)
Short message + [Go to dashboard].

---

## 5. Shared UI states (every page)

| State | Treatment |
|---|---|
| Loading | Skeleton blocks in final layout shapes (no spinners for whole pages) |
| Empty | Friendly message + one action (e.g. "No members yet — Add member") |
| Error | Plain-language message + Retry; never raw error text |
| Stale data | Data still shown + "Last updated 3 h ago" badge |
| Offline LLM | Chat still answers with template answers, labelled |
| Toasts | Small bottom toasts for saved / deleted, announced to screen readers |

Accessibility on every page: skip link, visible focus ring, keyboard-only usable, 44 px targets,
charts with table view, AQI always number + word + icon, `<html lang>` follows language.

---

## 6. Decisions (confirmed 2026-11-26)

1. **Landing page (4.1)**: yes — public landing page with live AQI for signed-out visitors
   (uses the public, rate-limited `GET /aqi/current` and `GET /geo/search`).
2. **Dashboard search pill (4.4)**: 3-segment "Where · When · Who" pill with the Rausch orb.
3. **Chat suggestions (4.7)**: left rail on desktop; chips above the input on mobile.
4. **Member avatars**: letter circles from the nickname (A, B, C).

### Decisions (confirmed 2026-11-27) — public site, family behind login

5. **Home page**: the public Dashboard is `/` for everyone (replaces decision 1). Guests see a
   short welcome strip at the top (what Vaayora does + Sign in); it disappears after sign-in.
   No separate welcome page. `/dashboard` redirects to `/`.
6. **Locked sections**: Family and Impact show a `SignInPrompt` card to guests (lock icon, one
   sentence, Sign in button that returns to the same page) instead of redirecting to `/login`.
   Settings shows only the language choice to guests.
7. **Guest chat (P5)**: general air questions without login, ~10 messages/hour; family questions
   get a sign-in reply built by code (no AI call, no family data loaded).
8. **Search pill**: guests and P2 get "Where · When"; "Who" is added when family data exists.
9. **Default location**: Delhi shown immediately; GPS permission asked only when the user taps
   "Use my location". Guest location is stored in the browser only.
10. **Forecast chart**: Recharts, lazy-loaded on the Dashboard, with table view and text summary.
11. **Onboarding is optional** (P3): after sign-in the Dashboard shows a "Set up your family" card;
    `/onboarding` has a "Do this later" link. Signed-in users with a saved home area see it on the
    Dashboard; a place picked in the search pill applies to that visit only.
12. **Dialogs** use the native `<dialog>` (`showModal`) for focus trapping and Escape; member form
    and confirmations (remove member, turn off health details, delete account) use it.
