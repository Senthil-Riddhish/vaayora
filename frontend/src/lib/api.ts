/**
 * The only place that calls `fetch`. Types are generated from the backend's OpenAPI schema
 * (`npm run gen:api` → `api-types.ts`); never hand-write API types.
 */
import type { components } from "./api-types";
import { cellCenter } from "./location";

type Schemas = components["schemas"];
export type AqiReading = Schemas["AqiReading"];
export type Forecast = Schemas["Forecast"];
export type HourlyAqi = Schemas["HourlyAqi"];
export type DayOutlook = Schemas["DayOutlook"];
export type TimeWindow = Schemas["TimeWindow"];
export type AirMap = Schemas["AirMap"];
export type MapCell = Schemas["MapCell"];
export type MapStation = Schemas["MapStation"];
export type MapWind = Schemas["MapWind"];
export type Direction = NonNullable<MapCell["direction"]>;
export type Place = Schemas["Place"];
export type ReversePlace = Schemas["ReversePlace"];
export type PollutantValue = Schemas["PollutantValue"];
export type Category = AqiReading["category"];
export type Pollutant = AqiReading["dominant_pollutant"];
export type WhyCode = NonNullable<AqiReading["why_today"]>[number];
export type Me = Schemas["Me"];
export type HomeLocation = Schemas["HomeLocation"];
export type Member = Schemas["Member"];
export type MemberIn = Schemas["MemberIn"];
export type MemberPatch = Schemas["MemberPatch"];
export type SettingsIn = Schemas["SettingsIn"];
export type AgeBand = Member["age_band"];
export type CommuteMode = Member["commute_mode"];
export type MaskType = Member["mask_type"];
export type Condition = Member["conditions"][number];
export type RoutineItem = Schemas["RoutineItem"];
export type RoutineKind = RoutineItem["kind"];
export type Effort = NonNullable<RoutineItem["effort"]>;
export type HomePurifier = Schemas["HomePurifier"];
export type PlansResponse = Schemas["PlansResponse"];
export type MemberPlan = Schemas["MemberPlan"];
export type MemberPlanResponse = Schemas["MemberPlanResponse"];
export type HourlyRisk = Schemas["HourlyRisk"];
export type RoutineAdvice = Schemas["RoutineAdvice"];
export type OutlookDay = Schemas["OutlookDay"];
export type StoryResponse = Schemas["StoryResponse"];
export type PlanStory = Schemas["PlanStory"];
export type RiskLevel = NonNullable<MemberPlan["max_risk"]>;
export type ImpactOptions = Schemas["ImpactOptions"];
export type MemberImpact = Schemas["MemberImpact"];
export type ImpactOption = Schemas["ImpactOption"];
export type ImpactOptionCode = ImpactOption["option"];
export type ActionLog = Schemas["ActionLog"];
export type ImpactSummary = Schemas["ImpactSummary"];
export type PurifierResult = Schemas["PurifierResult"];
export type PlanDay = "today" | "tomorrow";
export type ChatOut = Schemas["ChatOut"];
export type ChatChart = Schemas["ChatChart"];
export type ChatTurn = Schemas["ChatTurn"];
export type ChatHistoryOut = Schemas["ChatHistoryOut"];
export type ChatHistoryMessage = Schemas["ChatHistoryMessage"];

/** Error codes the UI knows how to explain (anything else becomes "generic"). */
const KNOWN_CODES = [
  "air_data_unavailable",
  "rate_limited",
  "unauthorized",
  "auth_unavailable",
  "database_unavailable",
  "consent_required",
  "health_consent_required",
  "health_storage_unavailable",
  "member_limit",
  "member_not_found",
  "condition_not_applicable",
  "account_delete_partial",
  "account_delete_unavailable",
  "home_required",
  "already_done",
  "option_not_available",
  "invalid_date",
  "reauth_required",
  "wrong_password", // client-side: re-entering the password failed
  "outside_coverage",
] as const;
export type ApiErrorCode = (typeof KNOWN_CODES)[number] | "network" | "generic";
const KNOWN = new Set<string>(KNOWN_CODES);

export class ApiError extends Error {
  constructor(
    readonly code: ApiErrorCode,
    readonly status: number,
  ) {
    super(code);
    this.name = "ApiError";
  }
}

// Dev falls back to the local API; a production build without the variable calls the same
// origin (and fails visibly) instead of silently calling localhost.
export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "")
).replace(/\/$/, "");

type Method = "GET" | "PUT" | "POST" | "PATCH" | "DELETE";

interface RequestOptions {
  params?: Record<string, string>;
  body?: unknown;
  /** Supabase access token for signed-in routes. */
  token?: string | null;
  signal?: AbortSignal | undefined;
}

async function request<T>(method: Method, path: string, options: RequestOptions = {}) {
  const { params, body, token, signal } = options;
  const query = params ? `?${new URLSearchParams(params).toString()}` : "";
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}${query}`, {
      method,
      headers,
      body: body === undefined ? null : JSON.stringify(body),
      signal: signal ?? null,
    });
  } catch (error) {
    if (signal?.aborted) throw error; // cancelled on purpose (e.g. location changed)
    throw new ApiError("network", 0);
  }
  if (!response.ok) {
    let code: ApiErrorCode = "generic";
    try {
      const payload = (await response.json()) as { error?: { code?: string } };
      const received = payload.error?.code;
      if (received && KNOWN.has(received)) code = received as ApiErrorCode;
    } catch {
      // non-JSON error body; keep "generic"
    }
    throw new ApiError(code, response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/**
 * Only the ~11 km grid-cell centre ever leaves the browser (it is also what the backend
 * uses), so request URLs and server logs never contain an exact location.
 */
function coords(lat: number, lon: number) {
  const center = cellCenter(lat, lon);
  return { lat: center.lat.toFixed(2), lon: center.lon.toFixed(2) };
}

export const api = {
  /** Light check with no database (also wakes a sleeping free-tier server). */
  health: (signal?: AbortSignal) => request<{ status: string }>("GET", "/health", { signal }),
  current: (lat: number, lon: number, signal?: AbortSignal) =>
    request<AqiReading>("GET", "/aqi/current", { params: coords(lat, lon), signal }),
  forecast: (lat: number, lon: number, signal?: AbortSignal) =>
    request<Forecast>("GET", "/aqi/forecast", { params: coords(lat, lon), signal }),
  /** The 5 x 5 block of ~11 km cells around a place, for the air map. */
  airMap: (lat: number, lon: number, signal?: AbortSignal) =>
    request<AirMap>("GET", "/aqi/map", { params: coords(lat, lon), signal }),
  searchPlaces: (q: string, lang: "en" | "hi", signal?: AbortSignal) =>
    request<Place[]>("GET", "/geo/search", { params: { q, lang }, signal }),
  reversePlace: (lat: number, lon: number, lang: "en" | "hi", signal?: AbortSignal) =>
    request<ReversePlace>("GET", "/geo/reverse", {
      params: { ...coords(lat, lon), lang },
      signal,
    }),
  purifier: (roomM2: number, cadrM3h: number, signal?: AbortSignal) =>
    request<PurifierResult>("GET", "/purifier", {
      params: { room_m2: String(roomM2), cadr_m3h: String(cadrM3h) },
      signal,
    }),
};

/**
 * Chat works for guests and signed-in users (the token, when present, unlocks family answers).
 * Only the grid-cell centre of the chosen place is sent, like every other location.
 */
export function sendChat(
  token: string | null,
  message: {
    message: string;
    history: ChatTurn[];
    language: "en" | "hi";
    place?: { lat: number; lon: number } | null;
    /** Signed in: the local date today's chat is saved under. */
    localDate?: string | null;
  },
) {
  const body: Record<string, unknown> = {
    message: message.message,
    history: message.history,
    language: message.language,
  };
  if (message.localDate) body.local_date = message.localDate;
  if (message.place) {
    const { lat, lon } = cellCenter(message.place.lat, message.place.lon);
    Object.assign(body, { lat, lon });
  }
  return request<ChatOut>("POST", "/chat", { token, body });
}

/** Today's saved chat (signed in only). */
export function chatHistory(token: string, localDate: string, signal?: AbortSignal) {
  return request<ChatHistoryOut>("GET", "/chat/history", {
    token,
    params: { local_date: localDate },
    signal,
  });
}

/** "Clear chat": deletes today's saved messages. */
export function clearChatHistory(token: string, localDate: string) {
  return request<undefined>("DELETE", "/chat/history", {
    token,
    params: { local_date: localDate },
  });
}

/** Signed-in routes. The token comes from the current Supabase session. */
export function accountApi(token: string | null) {
  return {
    me: (signal?: AbortSignal) => request<Me>("GET", "/me", { token, signal }),
    giveConsent: (health: boolean) =>
      request<Me>("PUT", "/me/consent", { token, body: { health } }),
    /** Home is sent as the grid-cell centre only, like every other location. */
    updateSettings: (settings: {
      language?: "en" | "hi";
      home?: HomeChoice;
      purifier?: HomePurifier | null;
      aiExplanations?: boolean;
    }) => {
      const body: SettingsIn = {
        language: settings.language ?? null,
        // undefined: leave it; null: remove it; a value: replace it.
        remove_purifier: settings.purifier === null,
      };
      if (settings.purifier) body.purifier = settings.purifier;
      if (settings.aiExplanations !== undefined) body.ai_explanations = settings.aiExplanations;
      if (settings.home) {
        const { lat, lon } = cellCenter(settings.home.lat, settings.home.lon);
        Object.assign(body, { lat, lon });
        if (settings.home.label) body.home_label = settings.home.label;
      }
      return request<Me>("PUT", "/me/settings", { token, body });
    },
    deleteAccount: () => request<undefined>("DELETE", "/me", { token }),
    members: (signal?: AbortSignal) => request<Member[]>("GET", "/members", { token, signal }),
    createMember: (member: MemberIn) =>
      request<Member>("POST", "/members", { token, body: member }),
    updateMember: (id: string, patch: MemberPatch) =>
      request<Member>("PATCH", `/members/${encodeURIComponent(id)}`, { token, body: patch }),
    deleteMember: (id: string) =>
      request<undefined>("DELETE", `/members/${encodeURIComponent(id)}`, { token }),
    plans: (day: PlanDay, signal?: AbortSignal) =>
      request<PlansResponse>("GET", "/plans", { token, params: { day }, signal }),
    memberPlan: (id: string, day: PlanDay, signal?: AbortSignal) =>
      request<MemberPlanResponse>("GET", `/plans/${encodeURIComponent(id)}`, {
        token,
        params: { day },
        signal,
      }),
    /** AI-written explanations of a member's plan (Groq only, checked, saved for the day). */
    memberStory: (id: string, day: PlanDay, language: "en" | "hi", signal?: AbortSignal) =>
      request<StoryResponse>("GET", `/plans/${encodeURIComponent(id)}/story`, {
        token,
        params: { day, language },
        signal,
      }),
    impactOptions: (localDate: string, signal?: AbortSignal) =>
      request<ImpactOptions>("GET", "/impact/options", {
        token,
        params: { local_date: localDate },
        signal,
      }),
    /** Only the choice is sent; the server computes the saving from the stored profile. */
    recordAction: (memberId: string, option: ImpactOptionCode, localDate: string) =>
      request<ActionLog>("POST", "/impact/actions", {
        token,
        body: { member_id: memberId, option, local_date: localDate },
      }),
    impactSummary: (month: string, signal?: AbortSignal) =>
      request<ImpactSummary>("GET", "/impact/summary", { token, params: { month }, signal }),
  };
}

export interface HomeChoice {
  /** Place name, or null for a GPS choice. */
  label: string | null;
  lat: number;
  lon: number;
}
