import { http, HttpResponse } from "msw";

import { API_BASE_URL, type Me, type Member, type MemberIn, type MemberPatch } from "../lib/api";

/**
 * A small in-memory stand-in for /me and /members, shaped like the backend (types generated
 * from its schema). Tests change it with `familyStore` and inspect `familyStore.requests`.
 */
const USER_ID = "11111111-1111-4111-8111-111111111111";
/** Same as the backend's CONSENT_VERSION. */
export const CONSENT_VERSION = "2026-11-28.2";
const TOKEN = "test-access-token";

export function makeMember(overrides: Partial<Member> = {}): Member {
  return {
    id: "aaaaaaaa-0000-4000-8000-000000000001",
    nickname: "Dad",
    age_band: "60_plus",
    commute_mode: "walk",
    commute_minutes: 20,
    outdoor_minutes: 45,
    mask_type: "n95",
    conditions: ["asthma"],
    routine: [],
    sleeps_in_purifier_room: false,
    reliever_inhaler: false,
    breathless_easily: false,
    created_at: "2026-11-27T05:00:00Z",
    ...overrides,
  };
}

interface Store {
  consent: { health: boolean; current: boolean } | null;
  home: Me["home"];
  language: "en" | "hi";
  purifier: NonNullable<Me["purifier"]> | null;
  aiExplanations: boolean;
  members: Member[];
  requests: { method: string; path: string; body: unknown }[];
  /** Force the next matching call to fail with this error code and status. */
  failNext: { method: string; path: string; code: string; status: number } | null;
}

function initial(): Store {
  return {
    consent: { health: true, current: true },
    home: { label: "New Delhi", grid_cell: "286_772", lat: 28.65, lon: 77.25 },
    language: "en",
    purifier: null,
    aiExplanations: true,
    members: [makeMember()],
    requests: [],
    failNext: null,
  };
}

export const familyStore: Store = initial();

export function resetFamilyStore() {
  Object.assign(familyStore, initial());
}

/** A brand-new account: nothing stored yet. */
export function newAccount() {
  Object.assign(familyStore, { consent: null, home: null, members: [] });
}

function me(): Me {
  const c = familyStore.consent;
  return {
    user_id: USER_ID,
    language: familyStore.language,
    home: familyStore.home,
    consent: c
      ? {
          version: c.current ? CONSENT_VERSION : "old",
          current_version: CONSENT_VERSION,
          given_at: "2026-11-27T05:00:00Z",
          health: c.health,
          is_current: c.current,
        }
      : null,
    member_count: familyStore.members.length,
    purifier: familyStore.purifier,
    ai_explanations: familyStore.aiExplanations,
    onboarding_complete: Boolean(c?.current && familyStore.home && familyStore.members.length),
    consent_version: CONSENT_VERSION,
  };
}

export const error = (code: string, status: number) =>
  HttpResponse.json({ error: { code, message: code } }, { status });

export async function guard(request: Request, path: string) {
  const body: unknown =
    request.method === "GET" || request.method === "DELETE" ? undefined : await request.json();
  familyStore.requests.push({ method: request.method, path, body });
  if (request.headers.get("authorization") !== `Bearer ${TOKEN}`) return error("unauthorized", 401);
  const fail = familyStore.failNext;
  if (fail && fail.method === request.method && fail.path === path) {
    familyStore.failNext = null;
    return error(fail.code, fail.status);
  }
  return body;
}

let nextId = 2;

export const familyHandlers = [
  http.get(`${API_BASE_URL}/me`, async ({ request }) => {
    const r = await guard(request, "/me");
    return r instanceof Response ? r : HttpResponse.json(me());
  }),
  http.put(`${API_BASE_URL}/me/consent`, async ({ request }) => {
    const r = await guard(request, "/me/consent");
    if (r instanceof Response) return r;
    const { health } = r as { health: boolean };
    familyStore.consent = { health, current: true };
    if (!health) {
      familyStore.members = familyStore.members.map((m) => ({
        ...m,
        conditions: [],
        reliever_inhaler: false,
        breathless_easily: false,
      }));
    }
    return HttpResponse.json(me());
  }),
  http.put(`${API_BASE_URL}/me/settings`, async ({ request }) => {
    const r = await guard(request, "/me/settings");
    if (r instanceof Response) return r;
    if (!familyStore.consent) return error("consent_required", 403);
    const body = r as {
      language?: "en" | "hi" | null;
      home_label?: string;
      lat?: number;
      lon?: number;
      purifier?: NonNullable<Me["purifier"]> | null;
      remove_purifier?: boolean;
      ai_explanations?: boolean | null;
    };
    if (body.language) familyStore.language = body.language;
    if (body.purifier) familyStore.purifier = body.purifier;
    else if (body.remove_purifier) familyStore.purifier = null;
    if (typeof body.ai_explanations === "boolean")
      familyStore.aiExplanations = body.ai_explanations;
    if (body.lat !== undefined && body.lon !== undefined) {
      const label = body.home_label ?? null;
      familyStore.home = { label, grid_cell: "x", lat: body.lat, lon: body.lon };
    }
    return HttpResponse.json(me());
  }),
  http.delete(`${API_BASE_URL}/me`, async ({ request }) => {
    const r = await guard(request, "/me");
    if (r instanceof Response) return r;
    newAccount(); // everything gone (the request log is kept for assertions)
    return new HttpResponse(null, { status: 204 });
  }),
  http.get(`${API_BASE_URL}/members`, async ({ request }) => {
    const r = await guard(request, "/members");
    return r instanceof Response ? r : HttpResponse.json(familyStore.members);
  }),
  http.post(`${API_BASE_URL}/members`, async ({ request }) => {
    const r = await guard(request, "/members");
    if (r instanceof Response) return r;
    const body = r as MemberIn;
    const member = makeMember({
      ...body,
      conditions: body.conditions ?? [],
      id: `aaaaaaaa-0000-4000-8000-${String(nextId++).padStart(12, "0")}`,
    });
    familyStore.members = [...familyStore.members, member];
    return HttpResponse.json(member, { status: 201 });
  }),
  http.patch(`${API_BASE_URL}/members/:id`, async ({ request, params }) => {
    const r = await guard(request, `/members/${String(params.id)}`);
    if (r instanceof Response) return r;
    const patch = r as MemberPatch;
    const found = familyStore.members.find((m) => m.id === params.id);
    if (!found) return error("member_not_found", 404);
    const updated: Member = {
      ...found,
      ...Object.fromEntries(Object.entries(patch).filter(([, v]) => v !== null && v !== undefined)),
    };
    familyStore.members = familyStore.members.map((m) => (m.id === found.id ? updated : m));
    return HttpResponse.json(updated);
  }),
  http.delete(`${API_BASE_URL}/members/:id`, async ({ request, params }) => {
    const r = await guard(request, `/members/${String(params.id)}`);
    if (r instanceof Response) return r;
    familyStore.members = familyStore.members.filter((m) => m.id !== params.id);
    return new HttpResponse(null, { status: 204 });
  }),
];
