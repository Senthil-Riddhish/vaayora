import { http, HttpResponse } from "msw";

import {
  API_BASE_URL,
  type ImpactOptionCode,
  type ImpactOptions,
  type Member,
  type MemberPlan,
  type PlanStory,
  type PlansResponse,
  type PurifierResult,
  type StoryResponse,
} from "../lib/api";
import { error, familyStore, guard } from "./familyFixtures";

/**
 * Stand-ins for /plans, /impact and /purifier, shaped like the backend. Plans are fixed sample
 * values (the real numbers are computed and tested in the backend); impact keeps "done today"
 * in memory so mark-as-done can be tested end to end.
 */
const TZ = "Asia/Kolkata";
const DAY_START = "2026-11-28T00:30:00Z"; // 06:00 IST

function hour(i: number) {
  return new Date(Date.parse(DAY_START) + i * 3_600_000).toISOString().replace(".000", "");
}

export function makePlan(member: Member, overrides: Partial<MemberPlan> = {}): MemberPlan {
  return {
    member_id: member.id,
    nickname: member.nickname,
    age_band: member.age_band,
    sensitivity: "higher",
    date: "2026-11-28",
    max_risk: "very_high",
    outdoor: "shorten",
    outdoor_scope: "best_window",
    mask: "n95_advised",
    mask_upgrade: true,
    mask_caution: true,
    best_window: {
      start: hour(9), // 15:00 IST
      end: hour(11),
      mean_aqi: 180,
      category: "moderate",
    },
    no_window_reason: null,
    peak_window: { start: hour(14), end: hour(16), mean_aqi: 360, category: "very_poor" },
    notes: ["commute_mask_quiet_roads"],
    indoor: ["windows_closed_peak", "avoid_indoor_smoke", "run_purifier", "air_out_in_best_window"],
    low_emission_tip: "to_metro",
    exposure: { usual_ug: 300, planned_ug: 120, avoided_ug: 180, avoided_pct: 60 },
    routine: [],
    inhaler_reminder: false,
    purifier: null,
    outlook: [],
    hourly: [],
    disclaimer: true,
    ...overrides,
  };
}

function hourlyRisk() {
  return Array.from({ length: 18 }, (_, i) => ({
    time: hour(i),
    aqi: i < 9 ? 250 : i < 11 ? 180 : 330,
    category: i < 9 ? ("poor" as const) : i < 11 ? ("moderate" as const) : ("very_poor" as const),
    risk: i < 9 || i >= 11 ? ("very_high" as const) : ("high" as const),
  }));
}

interface PlanStore {
  overrides: Partial<MemberPlan>;
  done: { memberId: string; option: ImpactOptionCode; kg: number }[];
  /** What GET /plans/:id/story answers (default: the AI was unavailable). */
  story: { source: StoryResponse["source"]; story?: PlanStory };
  storyRequests: string[];
}

export const planStore: PlanStore = {
  overrides: {},
  done: [],
  story: { source: "unavailable" },
  storyRequests: [],
};

export function resetPlanStore() {
  Object.assign(planStore, {
    overrides: {},
    done: [],
    story: { source: "unavailable" },
    storyRequests: [],
  });
}

function plansResponse(day: "today" | "tomorrow"): PlansResponse {
  return {
    day,
    date: day === "today" ? "2026-11-28" : "2026-11-29",
    grid_cell: "286_772",
    timezone: TZ,
    utc_offset_seconds: 19800,
    source: "open_meteo",
    fetched_at: "2026-11-28T03:00:00Z",
    is_stale: false,
    members: familyStore.members.map((m) => makePlan(m, planStore.overrides)),
  };
}

const OPTIONS: ImpactOptions["members"][number]["options"] = [
  { option: "work_from_home", co2_kg_day: 0.74, co2_kg_month: 16.2, tree_days_month: 271 },
  { option: "to_metro", co2_kg_day: 0.69, co2_kg_month: 15.1, tree_days_month: 253 },
  { option: "to_bus", co2_kg_day: 0.66, co2_kg_month: 14.6, tree_days_month: 244 },
];

function impactOptions(): ImpactOptions {
  return {
    days_per_month: 22,
    members: familyStore.members.map((m) => ({
      member_id: m.id,
      nickname: m.nickname,
      commute_mode: m.commute_mode,
      distance_km: m.commute_mode === "none" ? 0 : 20,
      options: m.commute_mode === "two_wheeler" || m.commute_mode === "car" ? OPTIONS : [],
      done_today: planStore.done.filter((d) => d.memberId === m.id).map((d) => d.option),
    })),
  };
}

export const planHandlers = [
  http.get(`${API_BASE_URL}/plans`, async ({ request }) => {
    const r = await guard(request, "/plans");
    if (r instanceof Response) return r;
    if (!familyStore.home) return error("home_required", 409);
    const day = new URL(request.url).searchParams.get("day") === "tomorrow" ? "tomorrow" : "today";
    return HttpResponse.json(plansResponse(day));
  }),
  http.get(`${API_BASE_URL}/plans/:id/story`, async ({ request, params }) => {
    const r = await guard(request, `/plans/${String(params.id)}/story`);
    if (r instanceof Response) return r;
    const member = familyStore.members.find((m) => m.id === params.id);
    if (!member) return error("member_not_found", 404);
    const url = new URL(request.url);
    planStore.storyRequests.push(url.search);
    const body: StoryResponse = {
      day: url.searchParams.get("day") === "tomorrow" ? "tomorrow" : "today",
      date: "2026-11-28",
      language: url.searchParams.get("language") === "hi" ? "hi" : "en",
      source: familyStore.aiExplanations ? planStore.story.source : "off",
      story: planStore.story.story ?? { routine: [], why: {} },
      disclaimer: true,
    };
    return HttpResponse.json(body);
  }),
  http.get(`${API_BASE_URL}/plans/:id`, async ({ request, params }) => {
    const r = await guard(request, `/plans/${String(params.id)}`);
    if (r instanceof Response) return r;
    const member = familyStore.members.find((m) => m.id === params.id);
    if (!member) return error("member_not_found", 404);
    const day = new URL(request.url).searchParams.get("day") === "tomorrow" ? "tomorrow" : "today";
    const { day: d, date: _date, members: _members, ...rest } = plansResponse(day);
    void _date;
    void _members;
    return HttpResponse.json({
      day: d,
      ...rest,
      plan: makePlan(member, { ...planStore.overrides, hourly: hourlyRisk() }),
    });
  }),
  http.get(`${API_BASE_URL}/impact/options`, async ({ request }) => {
    const r = await guard(request, "/impact/options");
    if (r instanceof Response) return r;
    return HttpResponse.json(impactOptions());
  }),
  http.post(`${API_BASE_URL}/impact/actions`, async ({ request }) => {
    const r = await guard(request, "/impact/actions");
    if (r instanceof Response) return r;
    const body = r as { member_id: string; option: ImpactOptionCode; local_date: string };
    if (planStore.done.some((d) => d.memberId === body.member_id && d.option === body.option)) {
      return error("already_done", 409);
    }
    const option = OPTIONS.find((o) => o.option === body.option);
    if (!option) return error("option_not_available", 422);
    planStore.done.push({ memberId: body.member_id, option: body.option, kg: option.co2_kg_day });
    return HttpResponse.json(
      {
        id: "bbbbbbbb-0000-4000-8000-000000000001",
        member_id: body.member_id,
        option: body.option,
        local_date: body.local_date,
        co2_kg: option.co2_kg_day,
      },
      { status: 201 },
    );
  }),
  http.get(`${API_BASE_URL}/impact/summary`, async ({ request }) => {
    const r = await guard(request, "/impact/summary");
    if (r instanceof Response) return r;
    const kg = planStore.done.reduce((sum, d) => sum + d.kg, 0);
    return HttpResponse.json({
      month: new URL(request.url).searchParams.get("month") ?? "2026-11",
      co2_kg: Math.round(kg * 100) / 100,
      actions: planStore.done.length,
      tree_days: Math.round(kg / (21.8 / 365)),
    });
  }),
  http.get(`${API_BASE_URL}/purifier`, ({ request }) => {
    const params = new URL(request.url).searchParams;
    const room = Number(params.get("room_m2"));
    const cadr = Number(params.get("cadr_m3h"));
    // Sample response only; the real formula is tested in the backend.
    const result: PurifierResult = {
      room_m2: room,
      height_m: 2.8,
      cadr_m3h: cadr,
      volume_m3: room * 2.8,
      air_changes_per_hour: 6,
      minutes_to_clean: 24,
      rating: "good",
    };
    return HttpResponse.json(result);
  }),
];
