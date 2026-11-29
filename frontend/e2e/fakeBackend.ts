/**
 * In-memory stand-in for the Vaayora API and Supabase sign-in, installed with page.route.
 * No real network, accounts or data: the journeys run the real app against fake servers.
 * Shapes follow the generated API types; numbers are sample values (the real ones are
 * computed and tested in the backend).
 */
import type { Page, Route } from "@playwright/test";

import type {
  ChatHistoryMessage,
  ChatOut,
  ImpactOptions,
  Me,
  Member,
  MemberPlan,
  PlansResponse,
  RoutineAdvice,
  StoryResponse,
} from "../src/lib/api";
import { makeAirMap, makeForecast, makeReading, PLACES } from "../src/test/airFixtures";

export const API = "http://api.e2e.test";
// A reserved .test name: anything the routes miss can never reach a real server.
export const SUPABASE = "https://e2e.supabase.test";
export const ANON_KEY = "sb_publishable_e2e_test_key_0000000000";
const USER_ID = "11111111-1111-4111-8111-111111111111";
const EMAIL = "asha@example.com";
const PASSWORD = "correct-horse";
const CONSENT_VERSION = "2026-11-28.2";

export interface Options {
  /** Start signed in (session already stored in the browser). */
  signedIn?: boolean;
  /** Signed-in account with nothing set up yet (no consent, home or family). */
  newAccount?: boolean;
  /** Every API call fails with 503 (except /health). */
  apiDown?: boolean;
  /** The health check answers only after this many ms (Render waking up). */
  healthDelayMs?: number;
  /** The AI that writes plan explanations is busy (the page keeps its own text). */
  aiDown?: boolean;
}

export const STORY = {
  en: "A smoggy morning for Dad, so keep the walk for the cleaner time later.",
  hi: "आज सुबह Dad के लिए हवा धुएँ वाली है, इसलिए सैर बाद में साफ़ समय पर करें।",
};

function session() {
  const now = Math.floor(Date.now() / 1000);
  return {
    access_token: "e2e-access-token",
    token_type: "bearer",
    expires_in: 3600,
    expires_at: now + 3600,
    refresh_token: "e2e-refresh-token",
    user: {
      id: USER_ID,
      aud: "authenticated",
      role: "authenticated",
      email: EMAIL,
      app_metadata: { provider: "email" },
      user_metadata: {},
      created_at: "2026-11-01T00:00:00Z",
    },
  };
}

function member(id: string, overrides: Partial<Member>): Member {
  return {
    id,
    nickname: "Dad",
    age_band: "60_plus",
    commute_mode: "car",
    commute_minutes: 60,
    outdoor_minutes: 45,
    mask_type: "surgical",
    conditions: ["asthma"],
    routine: [{ kind: "walk", start_hour: 6, minutes: 60, effort: "moderate" }],
    sleeps_in_purifier_room: false,
    reliever_inhaler: true,
    breathless_easily: false,
    created_at: "2026-11-01T05:00:00Z",
    ...overrides,
  };
}

function routineAdvice(m: Member, hours: { time: string }[]): RoutineAdvice[] {
  const best = makeForecast().days[0]?.best_window ?? null;
  return (m.routine ?? []).map((item, i) => {
    const start = hours[i * 3]?.time ?? hours[0]?.time ?? "2026-11-27T00:30:00Z";
    const end = new Date(Date.parse(start) + item.minutes * 60_000).toISOString();
    const movable = item.kind === "walk" || item.kind === "play" || item.kind === "exercise";
    return {
      kind: item.kind,
      start,
      end,
      minutes: item.minutes,
      effort: item.effort ?? "moderate",
      risk: "very_high",
      action: movable && best ? "move" : movable ? "shorten" : "fixed",
      move_to:
        movable && best
          ? { ...best, end: new Date(Date.parse(best.start) + item.minutes * 60_000).toISOString() }
          : null,
      move_to_risk: movable && best ? "high" : null,
      keep_short: movable && Boolean(best),
      travel_mask: movable ? null : m.age_band === "0_5" ? "not_for_age" : "n95_advised",
    };
  });
}

function plan(m: Member, withHourly: boolean): MemberPlan {
  const forecast = makeForecast();
  const day = forecast.days[0];
  const hourly = forecast.hours.slice(0, 18);
  return {
    member_id: m.id,
    nickname: m.nickname,
    age_band: m.age_band,
    sensitivity: "higher",
    date: day?.date ?? "2026-11-27",
    max_risk: "very_high",
    outdoor: "shorten",
    outdoor_scope: "best_window",
    mask: m.age_band === "0_5" ? "not_for_age" : "n95_advised",
    mask_upgrade: m.mask_type !== "n95",
    mask_caution: m.age_band === "60_plus",
    best_window: day?.best_window ?? null,
    no_window_reason: null,
    peak_window: day?.best_window ?? null,
    notes: ["car_windows_recirculate"],
    indoor: ["windows_closed_peak", "avoid_indoor_smoke", "run_purifier"],
    low_emission_tip: m.commute_mode === "car" ? "to_metro" : null,
    exposure: { usual_ug: 300, planned_ug: 120, avoided_ug: 180, avoided_pct: 60 },
    routine: routineAdvice(m, hourly),
    inhaler_reminder: m.reliever_inhaler ?? false,
    purifier: null,
    outlook: withHourly
      ? forecast.days.map((d, i) => ({
          date: d.date,
          max_risk: "very_high" as const,
          max_category: d.max_category,
          best_window: i < 3 ? d.best_window : null,
          less_certain: i >= 3,
        }))
      : [],
    hourly: withHourly
      ? hourly.map((h) => ({
          time: h.time,
          aqi: h.aqi,
          category: h.category,
          risk: h.aqi && h.aqi < 200 ? "high" : "very_high",
        }))
      : [],
    disclaimer: true,
  };
}

export async function installFakeBackend(page: Page, options: Options = {}) {
  const state = {
    signedIn: Boolean(options.signedIn || options.newAccount),
    consent: options.newAccount ? null : { health: true },
    home: (options.newAccount
      ? null
      : { label: "New Delhi", grid_cell: "286_772", lat: 28.65, lon: 77.25 }) as Me["home"],
    members: options.newAccount
      ? ([] as Member[])
      : [member("aaaaaaaa-0000-4000-8000-000000000001", {})],
    done: [] as string[],
    chat: [] as ChatHistoryMessage[],
    deleted: false,
    nextId: 2,
    aiExplanations: true,
    purifier: null as NonNullable<Me["purifier"]> | null,
    storyLanguages: [] as string[],
  };

  if (state.signedIn) {
    await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), [
      "sb-e2e-auth-token",
      JSON.stringify(session()),
    ] as const);
  }

  const me = (): Me => ({
    user_id: USER_ID,
    language: "en",
    home: state.home,
    consent: state.consent
      ? {
          version: CONSENT_VERSION,
          current_version: CONSENT_VERSION,
          given_at: "2026-11-28T05:00:00Z",
          health: state.consent.health,
          is_current: true,
        }
      : null,
    member_count: state.members.length,
    purifier: state.purifier,
    ai_explanations: state.aiExplanations,
    onboarding_complete: Boolean(state.consent && state.home && state.members.length),
    consent_version: CONSENT_VERSION,
  });

  const cors = {
    "access-control-allow-origin": "*",
    "access-control-allow-headers": "authorization, content-type, accept, accept-language",
    "access-control-allow-methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
  };
  const json = (route: Route, body: unknown, status = 200) =>
    route.fulfill({
      status,
      headers: cors,
      contentType: "application/json",
      body: JSON.stringify(body),
    });

  // ---- Supabase sign-in ------------------------------------------------------------------
  // Map tiles: a plain local style instead of OpenFreeMap, so journeys never touch the network.
  await page.route("https://tiles.openfreemap.org/**", (route) =>
    route.request().url().includes("/styles/")
      ? route.fulfill({
          contentType: "application/json",
          body: JSON.stringify({
            version: 8,
            sources: {},
            layers: [{ id: "bg", type: "background", paint: { "background-color": "#f7f7f7" } }],
          }),
        })
      : route.abort(),
  );
  await page.route(`${SUPABASE}/**`, async (route) => {
    const request = route.request();
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const url = new URL(request.url());
    if (url.pathname.endsWith("/token")) {
      const body = request.postDataJSON() as { password?: string };
      if (url.searchParams.get("grant_type") === "password" && body.password !== PASSWORD) {
        return json(
          route,
          { code: 400, error_code: "invalid_credentials", msg: "Invalid login credentials" },
          400,
        );
      }
      state.signedIn = true;
      return json(route, session());
    }
    if (url.pathname.endsWith("/signup")) {
      state.signedIn = true;
      state.consent = null;
      state.home = null;
      state.members = [];
      return json(route, session());
    }
    if (url.pathname.endsWith("/logout")) {
      state.signedIn = false;
      return route.fulfill({ status: 204, headers: cors });
    }
    if (url.pathname.endsWith("/user")) return json(route, session().user);
    return json(route, {});
  });

  // ---- Vaayora API -----------------------------------------------------------------------
  await page.route(`${API}/**`, async (route) => {
    const request = route.request();
    const method = request.method();
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const url = new URL(request.url());
    const path = url.pathname;

    if (path === "/health") {
      if (options.healthDelayMs) await new Promise((r) => setTimeout(r, options.healthDelayMs));
      return json(route, { status: "ok", version: "e2e" });
    }
    if (options.apiDown) {
      return json(route, { error: { code: "air_data_unavailable", message: "down" } }, 503);
    }

    // Public air data
    if (path === "/aqi/current") return json(route, makeReading());
    if (path === "/aqi/forecast") return json(route, makeForecast());
    if (path === "/aqi/map") return json(route, makeAirMap());
    if (path === "/geo/search") {
      const q = (url.searchParams.get("q") ?? "").toLowerCase();
      return json(
        route,
        PLACES.filter((p) => p.name.toLowerCase().startsWith(q.slice(0, 3))),
      );
    }
    if (path === "/geo/reverse") {
      return json(route, {
        place: { name: "Gurugram", region: "Haryana" },
        grid_cell: "284_770",
        source: "OpenStreetMap",
        attribution: "© OpenStreetMap contributors",
      });
    }
    if (path === "/purifier") {
      return json(route, {
        room_m2: Number(url.searchParams.get("room_m2")),
        height_m: 2.8,
        cadr_m3h: Number(url.searchParams.get("cadr_m3h")),
        volume_m3: 42,
        air_changes_per_hour: 6,
        minutes_to_clean: 24,
        rating: "good",
      });
    }

    // Chat (guests too)
    if (path === "/chat" && method === "POST") {
      const body = request.postDataJSON() as { message: string; local_date?: string };
      const answer: ChatOut = {
        reply: `Answer to: ${body.message}`,
        intent: "general",
        mode: "ai",
        language: "en",
        facts: {},
        chart: null,
        sources: [
          {
            source: "open_meteo",
            observed_at: "2026-11-28T03:00:00Z",
            is_stale: false,
            station_name: null,
          },
        ],
        disclaimer: null,
        sign_in_required: false,
        saved: false,
      };
      const signedIn = request.headers().authorization === "Bearer e2e-access-token";
      if (signedIn && body.local_date) {
        const stamp = new Date().toISOString();
        state.chat.push(
          {
            id: crypto.randomUUID(),
            role: "user",
            language: "en",
            text: body.message,
            answer: null,
            created_at: stamp,
          },
          {
            id: crypto.randomUUID(),
            role: "assistant",
            language: "en",
            text: answer.reply,
            answer,
            created_at: stamp,
          },
        );
        return json(route, { ...answer, saved: true });
      }
      return json(route, answer);
    }

    // Everything below needs a signed-in user.
    if (request.headers().authorization !== "Bearer e2e-access-token" || !state.signedIn) {
      return json(route, { error: { code: "unauthorized", message: "Please sign in." } }, 401);
    }
    if (path === "/me" && method === "GET") return json(route, me());
    if (path === "/me/consent") {
      state.consent = { health: Boolean((request.postDataJSON() as { health: boolean }).health) };
      return json(route, me());
    }
    if (path === "/me/settings") {
      const body = request.postDataJSON() as {
        home_label?: string;
        lat?: number;
        lon?: number;
        purifier?: NonNullable<Me["purifier"]> | null;
        remove_purifier?: boolean;
        ai_explanations?: boolean | null;
      };
      if (body.purifier) state.purifier = body.purifier;
      else if (body.remove_purifier) state.purifier = null;
      if (typeof body.ai_explanations === "boolean") state.aiExplanations = body.ai_explanations;
      if (body.lat !== undefined && body.lon !== undefined) {
        state.home = {
          label: body.home_label ?? null,
          grid_cell: "286_772",
          lat: body.lat,
          lon: body.lon,
        };
      }
      return json(route, me());
    }
    if (path === "/me" && method === "DELETE") {
      state.deleted = true;
      return route.fulfill({ status: 204, headers: cors });
    }
    if (path === "/members" && method === "GET") return json(route, state.members);
    if (path === "/members" && method === "POST") {
      const body = request.postDataJSON() as Partial<Member>;
      const created = member(`aaaaaaaa-0000-4000-8000-00000000000${state.nextId++}`, {
        ...body,
        conditions: body.conditions ?? [],
      });
      state.members.push(created);
      return json(route, created, 201);
    }
    if (path === "/plans") {
      const forecast = makeForecast();
      const response: PlansResponse = {
        day: url.searchParams.get("day") === "tomorrow" ? "tomorrow" : "today",
        date: forecast.days[0]?.date ?? "2026-11-27",
        grid_cell: "286_772",
        timezone: "Asia/Kolkata",
        utc_offset_seconds: 19800,
        source: "open_meteo",
        fetched_at: forecast.fetched_at,
        is_stale: false,
        members: state.members.map((m) => plan(m, false)),
      };
      return json(route, response);
    }
    if (path.startsWith("/plans/") && path.endsWith("/story")) {
      const language = url.searchParams.get("language") === "hi" ? "hi" : "en";
      state.storyLanguages.push(language);
      const response: StoryResponse = {
        day: "today",
        date: makeForecast().days[0]?.date ?? "2026-11-27",
        language,
        source: !state.aiExplanations ? "off" : options.aiDown ? "unavailable" : "ai",
        story:
          state.aiExplanations && !options.aiDown
            ? { brief: STORY[language], routine: [], why: {}, next_days: null }
            : { routine: [], why: {} },
        disclaimer: true,
      };
      return json(route, response);
    }
    if (path.startsWith("/plans/")) {
      const m = state.members.find((x) => path.endsWith(x.id));
      if (!m) return json(route, { error: { code: "member_not_found", message: "x" } }, 404);
      return json(route, {
        day: "today",
        grid_cell: "286_772",
        timezone: "Asia/Kolkata",
        utc_offset_seconds: 19800,
        source: "open_meteo",
        fetched_at: makeForecast().fetched_at,
        is_stale: false,
        plan: plan(m, true),
      });
    }
    if (path === "/impact/options") {
      const response: ImpactOptions = {
        days_per_month: 22,
        members: state.members.map((m) => ({
          member_id: m.id,
          nickname: m.nickname,
          commute_mode: m.commute_mode,
          distance_km: 20,
          options:
            m.commute_mode === "car"
              ? [
                  {
                    option: "to_metro",
                    co2_kg_day: 2.64,
                    co2_kg_month: 58.1,
                    tree_days_month: 972,
                  },
                  { option: "to_bus", co2_kg_day: 2.5, co2_kg_month: 55, tree_days_month: 921 },
                ]
              : [],
          done_today: state.done.includes(m.id) ? ["to_metro"] : [],
        })),
      };
      return json(route, response);
    }
    if (path === "/impact/actions") {
      const body = request.postDataJSON() as {
        member_id: string;
        option: string;
        local_date: string;
      };
      state.done.push(body.member_id);
      return json(route, { id: crypto.randomUUID(), co2_kg: 2.64, ...body }, 201);
    }
    if (path === "/impact/summary") {
      const actions = state.done.length;
      return json(route, {
        month: url.searchParams.get("month"),
        co2_kg: actions * 2.64,
        actions,
        tree_days: actions * 44,
      });
    }
    if (path === "/chat/history" && method === "GET") {
      return json(route, { local_date: url.searchParams.get("local_date"), messages: state.chat });
    }
    if (path === "/chat/history" && method === "DELETE") {
      state.chat = [];
      return route.fulfill({ status: 204, headers: cors });
    }
    return json(route, { error: { code: "not_found", message: path } }, 404);
  });

  return { state, password: PASSWORD, email: EMAIL };
}
