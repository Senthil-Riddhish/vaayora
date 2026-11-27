# frontend/CLAUDE.md

Loaded when working in `frontend/`. Root `CLAUDE.md` rules still apply; quality gates are in
`docs/WORKFLOW.md` §5 (accessibility details in §5.5).

## Design
- Follow the design in `frontend/DESIGN-airbnb.md` for all UI work (layout, colours, typography,
  spacing, components). If it conflicts with the accessibility rules below, accessibility wins.
- The UI must feel **classy, clean and proper**. Apply these principles on every screen:
  - **Restraint**: one primary action per view; Rausch used for 1–2 moments per screen; mostly
    white canvas + ink. No gradients, no decorative clutter, no emojis in the UI (line icons only).
  - **Clear hierarchy**: one focal point per section (e.g. the AQI number); size, weight and
    spacing — not colour — carry hierarchy.
  - **Consistency**: only design tokens (colours, type scale, radii, spacing, the single shadow);
    no ad-hoc values. Same component = same look and behaviour everywhere.
  - **Alignment & rhythm**: 4/8 px spacing grid, aligned edges, consistent gutters, generous
    whitespace between sections (64 px), tighter inside cards.
  - **Readability**: max ~70 characters per line, sentence case, plain words, numbers with units.
  - **Feedback**: every action shows a state (hover, focus, pressed, loading, success, error);
    skeletons instead of spinners; no layout shift.
  - **Calm motion**: short, subtle transitions (150–200 ms), none when reduced motion is on.
  - **Polish**: no orphan words in headings, no truncated text without a tooltip, empty and
    error states designed as carefully as the happy path, pixel-checked at 320 / 768 / 1280 / 1440 px.

## Rules
- TypeScript `strict`; no `any`. API types are generated from the backend OpenAPI schema
  (`npm run gen:api`, added in P2), never hand-written.
- Design tokens live in `src/styles/index.css` (`@theme`, Tailwind v4). Use token classes only
  (`bg-primary`, `text-ink`, `text-display-xl`, `rounded-md`, `shadow-float`, `tablet:`/`desktop:`
  breakpoints at 744 / 1128 px) — never raw hex colours, and no font sizes, radii or shadows
  outside the design scale (reading widths like `max-w-[60ch]` are fine).
- Every page sets its tab title with `useDocumentTitle()` and has exactly one `<h1>`.
- All user-facing text goes through i18n (`src/i18n/en.json`, `src/i18n/hi.json`). Add both keys
  in the same change. `<html lang>` follows the active language.
- English is the default. The `LanguageSelector` in the top bar (every page, including Login)
  switches all UI text and chat replies to Hindi; the choice is saved (localStorage + profile).
  Turn API codes into text with i18n; send the active language with every chat request.
- The browser only ever sees `VITE_API_BASE_URL`, `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`.
- Never compute AQI, risk or impact in the frontend. Display what the API returns, including
  source, timestamp and the stale flag.
- Charts: the data comes from the API's chart spec. Every chart has a table view and a text summary.

## Accessibility (WCAG 2.2 AA + low-end phones)
- AQI = number + category word + icon, never colour alone. Contrast ≥ 4.5:1 text, ≥ 3:1 UI.
- Semantic elements first (`button`, `nav`, `main`, `label`); visible focus; touch targets ≥ 44 px.
- Chat replies render in an `aria-live="polite"` region.
- Respect `prefers-reduced-motion`. Layout works at 320 px and 200 % zoom.
- Lazy-load Leaflet and Recharts per route; initial JS ≤ 200 KB gzip.

## Structure
- `pages/` are route-level and lazy-loaded; `components/` are presentational and tested with
  Vitest + Testing Library + `vitest-axe`; `lib/api.ts` is the only place that calls `fetch`.
- Mock the API with MSW in tests; no real network.

## Commands
```bash
npm install
npm run dev        # http://localhost:5173
npm run lint && npm run typecheck && npm test
npm run build      # then check the bundle size report
npx playwright test
```
