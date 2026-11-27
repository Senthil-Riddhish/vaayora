import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { server } from "../test/server";
import { API_BASE_URL, ApiError, api } from "./api";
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
