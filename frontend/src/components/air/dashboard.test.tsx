import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import i18n from "../../i18n";
import { API_BASE_URL } from "../../lib/api";
import { makeForecast, makeReading } from "../../test/airFixtures";
import { server } from "../../test/server";
import { authState, renderApp } from "../../test/utils";

async function openHome(auth = authState("signedOut")) {
  const utils = renderApp("/", auth);
  await screen.findByText("Indian AQI");
  return utils;
}

function useReading(overrides: Parameters<typeof makeReading>[0]) {
  server.use(
    http.get(`${API_BASE_URL}/aqi/current`, () => HttpResponse.json(makeReading(overrides))),
  );
}

describe("public dashboard", () => {
  it("shows the official AQI with category word, source, freshness and reasons", async () => {
    await openHome();
    const card = screen.getByRole("region", { name: /Air now · New Delhi/ });
    expect(within(card).getByText("310")).toBeInTheDocument();
    expect(within(card).getByText("Very poor")).toBeInTheDocument();
    expect(within(card).getByText(/Main pollutant: PM2.5/)).toBeInTheDocument();
    expect(within(card).getByText(/24-hour average, CPCB method/)).toBeInTheDocument();
    expect(
      within(card).getByText("Measured at ITO, New Delhi - CPCB, 2.5 km away"),
    ).toBeInTheDocument();
    expect(within(card).getByText(/Updated 12 minutes ago/)).toBeInTheDocument();
    expect(within(card).queryByText("Data may be out of date")).not.toBeInTheDocument();
    expect(within(card).getByText(/Calm winds/)).toBeInTheDocument();
    expect(within(card).getByText(/Respiratory illness on prolonged exposure/)).toBeInTheDocument();
  });

  it("shows the welcome strip and family sign-in only to guests", async () => {
    await openHome();
    expect(screen.getByRole("link", { name: "Sign in for your family plan" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /advice for each family member/ })).toBeInTheDocument();
  });

  it("greets signed-in users and hides the guest prompts", async () => {
    await openHome(authState("signedIn"));
    expect(screen.getByRole("heading", { level: 1, name: /Good/ })).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Sign in for your family plan" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /advice for each family member/ }),
    ).not.toBeInTheDocument();
  });

  it("flags stale data and model estimates", async () => {
    useReading({ is_stale: true, source: "open_meteo", station_name: null });
    await openHome();
    const now = screen.getByRole("region", { name: /Air now/ });
    expect(within(now).getByText("Data may be out of date")).toBeInTheDocument();
    expect(
      within(now).getByText("Estimate from the Open-Meteo air-quality model"),
    ).toBeInTheDocument();
  });

  it("gives today's advice with the cleanest window, and switches to tomorrow", async () => {
    const user = userEvent.setup();
    await openHome();
    const advice = await screen.findByRole("region", { name: "Today's advice" });
    expect(within(advice).getByText(/Avoid outdoor exercise/)).toBeInTheDocument();
    expect(within(advice).getByText(/4:00\s?pm – 6:00\s?pm/i)).toBeInTheDocument();
    expect(
      within(advice).getByText("About 162 · Moderately polluted (hourly estimate)"),
    ).toBeInTheDocument();
    expect(within(advice).getByText(/Not medical advice/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Tomorrow" }));
    const tomorrow = screen.getByRole("region", { name: "Tomorrow's advice" });
    expect(within(tomorrow).getByText(/3:00\s?pm – 5:00\s?pm/i)).toBeInTheDocument();
    expect(within(tomorrow).getByText("404")).toBeInTheDocument();
    expect(within(tomorrow).getByText(/Stay indoors if you can/)).toBeInTheDocument();
    expect(screen.getByText(/Worst hour tomorrow: 404 \(Severe\)/)).toBeInTheDocument();
  });

  it("shows the forecast as a chart, and as a table with all 72 hours", async () => {
    const user = userEvent.setup();
    await openHome();
    const chart = await screen.findByRole("figure", { name: /Bar chart of the hourly AQI/ });
    // The air map card has its own Table button: work inside the forecast section.
    const forecast = chart.closest("section");
    if (!forecast) throw new Error("no forecast section");
    expect(
      screen.getByText(/Worst hour today: 360 \(Very poor\)\. Cleanest time/),
    ).toBeInTheDocument();
    await user.click(within(forecast).getByRole("button", { name: "Table" }));
    expect(within(forecast).getByRole("button", { name: "Table" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const table = screen.getByRole("table", { name: "Hourly AQI forecast" });
    expect(within(table).getAllByRole("row")).toHaveLength(73);
  });

  it("lists pollutants with units and marks the main one", async () => {
    await openHome();
    const grid = screen.getByRole("region", { name: "Pollutants" });
    expect(within(grid).getByText("Main pollutant")).toBeInTheDocument();
    expect(within(grid).getByText("1.9")).toBeInTheDocument();
    expect(within(grid).getByText("mg/m³")).toBeInTheDocument();
    expect(within(grid).getAllByText("Not measured")).toHaveLength(2);
    const weather = screen.getByRole("region", { name: "Weather" });
    expect(within(weather).getByText("150 m")).toBeInTheDocument();
  });

  it("explains errors in plain words and retries", async () => {
    const user = userEvent.setup();
    let calls = 0;
    server.use(
      http.get(`${API_BASE_URL}/aqi/current`, () => {
        calls += 1;
        return calls === 1
          ? HttpResponse.json(
              { error: { code: "air_data_unavailable", message: "x" } },
              { status: 503 },
            )
          : HttpResponse.json(makeReading());
      }),
    );
    renderApp("/");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Air-quality data is unavailable right now.");
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Indian AQI")).toBeInTheDocument();
  });

  it("handles rate limits and forecast errors separately from the reading", async () => {
    server.use(
      http.get(`${API_BASE_URL}/aqi/forecast`, () =>
        HttpResponse.json({ error: { code: "rate_limited", message: "x" } }, { status: 429 }),
      ),
    );
    await openHome();
    expect(await screen.findByText(/Too many requests/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Today's advice" })).not.toBeInTheDocument();
  });

  it("shows category names in Hindi when Hindi is selected", async () => {
    await i18n.changeLanguage("hi");
    renderApp("/");
    expect(await screen.findByText("भारतीय AQI")).toBeInTheDocument();
    expect(screen.getAllByText("बहुत ख़राब").length).toBeGreaterThan(0);
  });
});

describe("location search", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("searches places, picks one with the keyboard, and remembers it", async () => {
    const user = userEvent.setup();
    const requested: string[] = [];
    server.events.on("request:start", ({ request }) => {
      if (request.url.includes("/aqi/current")) requested.push(request.url);
    });
    await openHome();
    const input = screen.getByRole("combobox", { name: /Where/ });
    await user.type(input, "Mum");
    const listbox = await screen.findByRole("listbox", { name: "Matching places" });
    expect(within(listbox).getAllByRole("option")).toHaveLength(2);
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowUp}");
    expect(input).toHaveAttribute(
      "aria-activedescendant",
      within(listbox).getAllByRole("option")[0]?.id,
    );
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("region", { name: /Air now · Mumbai/ })).toBeInTheDocument();
    expect(JSON.parse(window.localStorage.getItem("vaayora.location") ?? "{}")).toMatchObject({
      kind: "search",
      name: "Mumbai",
    });
    await waitFor(() => expect(requested.some((url) => url.includes("lat=19.05"))).toBe(true));
    server.events.removeAllListeners();
  });

  it("selects a place with the mouse and closes the list with Escape", async () => {
    const user = userEvent.setup();
    await openHome();
    const input = screen.getByRole("combobox", { name: /Where/ });
    await user.type(input, "Mum");
    await screen.findByRole("listbox");
    await user.keyboard("{Escape}");
    expect(input).toHaveAttribute("aria-expanded", "false");
    await user.type(input, "b");
    await user.click(await screen.findByRole("option", { name: /Mumbra/ }));
    expect(await screen.findByRole("region", { name: /Air now · Mumbra/ })).toBeInTheDocument();
  });

  it("says when nothing matches", async () => {
    const user = userEvent.setup();
    await openHome();
    await user.type(screen.getByRole("combobox", { name: /Where/ }), "zzzz");
    expect(await screen.findByText(/No places found/)).toBeInTheDocument();
  });

  it("uses the browser location only when asked", async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 19.1, longitude: 72.9 } } as GeolocationPosition),
    );
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    await openHome();
    expect(getCurrentPosition).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Use my location" }));
    expect(await screen.findByRole("region", { name: /Air now · Near you/ })).toBeInTheDocument();
  });

  it("explains a denied location permission", async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn((_ok: PositionCallback, fail: PositionErrorCallback) =>
      fail({ code: 1, PERMISSION_DENIED: 1 } as GeolocationPositionError),
    );
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    await openHome();
    await user.click(screen.getByRole("button", { name: "Use my location" }));
    expect(await screen.findByText(/Location permission was denied/)).toBeInTheDocument();
  });

  it("restores a remembered place and ignores broken stored values", async () => {
    window.localStorage.setItem(
      "vaayora.location",
      JSON.stringify({ kind: "search", name: "Pune", lat: 18.5, lon: 73.8 }),
    );
    await openHome();
    expect(screen.getByRole("region", { name: /Air now · Pune/ })).toBeInTheDocument();
  });

  it("falls back to Delhi when the stored place is invalid", async () => {
    window.localStorage.setItem("vaayora.location", JSON.stringify({ kind: "x", lat: 999 }));
    await openHome();
    expect(screen.getByRole("region", { name: /Air now · New Delhi/ })).toBeInTheDocument();
  });
});

describe("forecast without a daytime window", () => {
  it("says so instead of inventing a time", async () => {
    const forecast = makeForecast();
    forecast.days = forecast.days.map((d) => ({ ...d, best_window: null }));
    server.use(http.get(`${API_BASE_URL}/aqi/forecast`, () => HttpResponse.json(forecast)));
    await openHome();
    expect(await screen.findByText(/No daytime forecast is available/)).toBeInTheDocument();
    expect(
      screen.getByText("Worst hour today: 360 (Very poor). Hourly estimate."),
    ).toBeInTheDocument();
  });
});

describe("review fixes", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("explains when this hour is much worse than the 24-hour number", async () => {
    useReading({ aqi: 150, category: "moderate" });
    await openHome();
    expect(
      await screen.findByText(/Right now the hourly level is about 360 \(Very poor\)/),
    ).toBeInTheDocument();
  });

  it("explains station delay instead of a bare stale badge", async () => {
    useReading({ is_stale: true });
    await openHome();
    expect(screen.getByText("Station readings arrive 1–3 hours late")).toBeInTheDocument();
  });

  it("shows 500+ when the index is capped", async () => {
    useReading({ aqi: 500, category: "severe" });
    await openHome();
    expect(screen.getByText("500+")).toBeInTheDocument();
  });

  it("names the forecast source and time, and warns when even the best window is bad", async () => {
    const forecast = makeForecast();
    forecast.days = forecast.days.map((d) =>
      d.best_window ? { ...d, best_window: { ...d.best_window, category: "poor" } } : d,
    );
    server.use(http.get(`${API_BASE_URL}/aqi/forecast`, () => HttpResponse.json(forecast)));
    await openHome();
    expect(await screen.findByText(/Even the cleanest time is Poor/)).toBeInTheDocument();
    expect(
      screen.getByText(/Source: Open-Meteo air-quality model \(CAMS\) · updated/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Hourly estimates from Open-Meteo, updated/)).toBeInTheDocument();
  });

  it("says when today's daytime hours are over", async () => {
    const forecast = makeForecast();
    forecast.days = forecast.days.map((d, i) =>
      i === 0 ? { ...d, best_window: null, no_window_reason: "past" } : d,
    );
    server.use(http.get(`${API_BASE_URL}/aqi/forecast`, () => HttpResponse.json(forecast)));
    await openHome();
    expect(await screen.findByText(/No daytime hours left today/)).toBeInTheDocument();
  });

  it("announces how many places were found and clears on a second Escape", async () => {
    const user = userEvent.setup();
    await openHome();
    const input = screen.getByRole("combobox", { name: /Where/ });
    await user.type(input, "Mum");
    expect(await screen.findByText(/2 places found/)).toBeInTheDocument();
    expect(input).toHaveAttribute("aria-expanded", "true");
    await user.keyboard("{Escape}");
    expect(input).toHaveAttribute("aria-expanded", "false");
    expect(input).toHaveValue("Mum");
    await user.keyboard("{Escape}");
    expect(input).toHaveValue("");
  });

  it("keeps only the grid-cell centre of a GPS fix", async () => {
    const user = userEvent.setup();
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 19.1234567, longitude: 72.8765432 } } as GeolocationPosition),
    );
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    await openHome();
    await user.click(screen.getByRole("button", { name: "Use my location" }));
    await screen.findByRole("region", { name: /Air now · Near you/ });
    const stored = JSON.parse(window.localStorage.getItem("vaayora.location") ?? "{}");
    expect(stored).toMatchObject({ kind: "gps", lat: 19.15, lon: 72.85 });
  });

  it("names the town around a GPS fix, sending only the grid-cell centre", async () => {
    const user = userEvent.setup();
    const asked: URLSearchParams[] = [];
    server.use(
      http.get(`${API_BASE_URL}/geo/reverse`, ({ request }) => {
        const params = new URL(request.url).searchParams;
        asked.push(params);
        const hindi = params.get("lang") === "hi";
        return HttpResponse.json({
          place: hindi
            ? { name: "मुंबई", region: "महाराष्ट्र" }
            : { name: "Mumbai", region: "Maharashtra" },
          grid_cell: "191_728",
          source: "OpenStreetMap",
          attribution: "© OpenStreetMap contributors",
        });
      }),
    );
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 19.1234567, longitude: 72.8765432 } } as GeolocationPosition),
    );
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    await openHome();
    await user.click(screen.getByRole("button", { name: "Use my location" }));
    expect(
      await screen.findByRole("region", { name: /Air now · Near Mumbai, Maharashtra/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/· Near Mumbai, Maharashtra/, { selector: "label span" }),
    ).toBeInTheDocument(); // location box
    expect(asked[0]?.get("lat")).toBe("19.15");
    expect(asked[0]?.get("lon")).toBe("72.85");
    expect(asked.map((q) => q.toString()).join()).not.toContain("19.123");

    await i18n.changeLanguage("hi");
    expect(
      await screen.findByText(/मुंबई, महाराष्ट्र के पास/, { selector: "label span" }),
    ).toBeInTheDocument();
    await i18n.changeLanguage("en");
  });

  it("keeps 'Near you' when no town name is known", async () => {
    const user = userEvent.setup();
    server.use(
      http.get(`${API_BASE_URL}/geo/reverse`, () => new HttpResponse(null, { status: 503 })),
    );
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 19.1, longitude: 72.9 } } as GeolocationPosition),
    );
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    await openHome();
    await user.click(screen.getByRole("button", { name: "Use my location" }));
    expect(await screen.findByRole("region", { name: /Air now · Near you/ })).toBeInTheDocument();
  });
});
