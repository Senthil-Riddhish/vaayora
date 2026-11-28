import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { server } from "../test/server";
import { API_BASE_URL, ApiError, accountApi, api } from "./api";
import { formatRelative } from "./format";
import { readStoredLocation } from "./location";

async function expectCode(promise: Promise<unknown>, code: string) {
  await expect(promise).rejects.toMatchObject({ name: "ApiError", code });
}

describe("api client", () => {
  it("sends only the grid-cell centre, never the exact point", async () => {
    let url = "";
    server.use(
      http.get(`${API_BASE_URL}/aqi/forecast`, ({ request }) => {
        url = request.url;
        return HttpResponse.json({});
      }),
    );
    await api.forecast(28.613912345, 77.20901, undefined);
    expect(url).toContain("lat=28.65");
    expect(url).toContain("lon=77.25");
    expect(url).not.toContain("28.6139");
  });

  it("maps known error codes and hides unknown ones", async () => {
    server.use(
      http.get(`${API_BASE_URL}/aqi/current`, () =>
        HttpResponse.json({ error: { code: "rate_limited" } }, { status: 429 }),
      ),
    );
    await expectCode(api.current(1, 2), "rate_limited");
    server.use(
      http.get(`${API_BASE_URL}/aqi/current`, () =>
        HttpResponse.json({ error: { code: "internal_detail" } }, { status: 500 }),
      ),
    );
    await expectCode(api.current(1, 2), "generic");
    server.use(
      http.get(`${API_BASE_URL}/aqi/current`, () => new HttpResponse("<html>", { status: 502 })),
    );
    await expectCode(api.current(1, 2), "generic");
  });

  it("reports network failures", async () => {
    server.use(http.get(`${API_BASE_URL}/geo/search`, () => HttpResponse.error()));
    await expectCode(api.searchPlaces("delhi", "en"), "network");
  });

  it("lets aborts through untouched", async () => {
    const controller = new AbortController();
    controller.abort();
    await expect(api.current(1, 2, controller.signal)).rejects.not.toBeInstanceOf(ApiError);
  });
});

describe("account api", () => {
  it("sends the login token and only the grid-cell centre for home", async () => {
    let auth: string | null = null;
    let body: unknown = null;
    server.use(
      http.put(`${API_BASE_URL}/me/settings`, async ({ request }) => {
        auth = request.headers.get("authorization");
        body = await request.json();
        return HttpResponse.json({});
      }),
    );
    await accountApi("tok-123").updateSettings({
      home: { label: "Delhi", lat: 28.613912, lon: 77.20901 },
    });
    expect(auth).toBe("Bearer tok-123");
    expect(body).toEqual({
      language: null,
      remove_purifier: false,
      home_label: "Delhi",
      lat: 28.65,
      lon: 77.25,
    });
  });

  it("maps family error codes and handles empty 204 responses", async () => {
    server.use(
      http.post(`${API_BASE_URL}/members`, () =>
        HttpResponse.json({ error: { code: "health_consent_required" } }, { status: 403 }),
      ),
      http.delete(`${API_BASE_URL}/members/:id`, () => new HttpResponse(null, { status: 204 })),
    );
    const account = accountApi("tok");
    await expectCode(
      account.createMember({
        nickname: "A",
        age_band: "18_59",
        commute_mode: "none",
        commute_minutes: 0,
        outdoor_minutes: 0,
        mask_type: "none",
        sleeps_in_purifier_room: false,
        reliever_inhaler: false,
        breathless_easily: false,
      }),
      "health_consent_required",
    );
    await expect(account.deleteMember("a/b")).resolves.toBeUndefined();
  });

  it("sends no Authorization header without a session", async () => {
    let auth: string | null = "unset";
    server.use(
      http.get(`${API_BASE_URL}/me`, ({ request }) => {
        auth = request.headers.get("authorization");
        return HttpResponse.json({ error: { code: "unauthorized" } }, { status: 401 });
      }),
    );
    await expectCode(accountApi(null).me(), "unauthorized");
    expect(auth).toBeNull();
  });
});

describe("helpers", () => {
  it("formats relative time in minutes, hours and days", () => {
    const now = new Date("2026-11-27T12:00:00Z");
    expect(formatRelative("2026-11-27T11:48:00Z", now)).toBe("12 minutes ago");
    expect(formatRelative("2026-11-27T09:00:00Z", now)).toBe("3 hours ago");
    expect(formatRelative("2026-11-24T12:00:00Z", now)).toBe("3 days ago");
  });

  it("falls back to Delhi when storage holds junk", () => {
    window.localStorage.setItem("vaayora.location", "{not json");
    expect(readStoredLocation().name).toBe("New Delhi");
  });
});
