import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import i18n from "../../i18n";
import { API_BASE_URL } from "../../lib/api";
import { makeAirMap } from "../../test/airFixtures";
import { server } from "../../test/server";
import { familyStore } from "../../test/familyFixtures";
import { authState, axeViolations, renderApp } from "../../test/utils";

// The real map needs WebGL (not in jsdom): a stand-in shows what it was given.
const unavailable = vi.hoisted(() => ({ reason: null as null | "webgl" | "tiles" }));
vi.mock("./AirMapView", async () => {
  const { useEffect } = await import("react");
  return {
    STYLE_URL: "https://tiles.example/style.json",
    default: function FakeMap(props: {
      label: string;
      hour: number;
      mode: string;
      here: { you: boolean; name: string } | null;
      onUnavailable: (r: "webgl" | "tiles") => void;
    }) {
      useEffect(() => {
        if (unavailable.reason) props.onUnavailable(unavailable.reason);
      });
      return (
        <div
          role="group"
          aria-label={props.label}
          data-hour={props.hour}
          data-mode={props.mode}
          data-pin={props.here ? (props.here.you ? "you" : props.here.name) : ""}
        />
      );
    },
  };
});

async function openCard() {
  const view = renderApp("/");
  const card = await screen.findByRole("region", { name: "Air around you" });
  await within(card).findByRole("group", { name: /Map of the air around/ });
  return { ...view, card };
}

describe("Air around you", () => {
  it("says what the map shows, in words, and has no axe violations", async () => {
    const { container, card } = await openCard();
    // Shown once, and repeated in a hidden live region that speaks it once the slider settles.
    expect(
      within(card).getAllByText(
        "Air looks worst to the north-east: about 420 (hourly estimate), Severe. Cleaner to the south-west: about 180, Moderately polluted.",
      )[0],
    ).toBeInTheDocument();
    expect(within(card).getByText(/About 55 km around New Delhi/)).toBeInTheDocument();
    expect(
      within(card).getByText("Wind 6 km/h, moving polluted air towards the south-east"),
    ).toBeInTheDocument();
    expect(
      within(card).getByText(/Estimates: Open-Meteo \(CAMS global\), updated/),
    ).toBeInTheDocument();
    // The map's own description includes the same summary.
    expect(
      within(card)
        .getByRole("group", { name: /Map of the air/ })
        .getAttribute("aria-label"),
    ).toContain("Air looks worst");
    expect(await axeViolations(container)).toEqual([]);
  });

  it("moves through the next 3 days with the slider", async () => {
    const { card } = await openCard();
    const slider = within(card).getByRole("slider", { name: /Time/ });
    expect(slider).toHaveAttribute("aria-valuetext", "Now");
    fireEvent.change(slider, { target: { value: "12" } });
    expect(slider.getAttribute("aria-valuetext")).not.toBe("Now");
    expect(within(card).getByRole("group", { name: /Map of the air/ })).toHaveAttribute(
      "data-hour",
      "12",
    );
    const user = userEvent.setup();
    await user.click(within(card).getByRole("button", { name: "Back to now" }));
    expect(slider).toHaveAttribute("aria-valuetext", "Now");
  });

  it("switches between 3D and flat, and to a table of every square", async () => {
    const user = userEvent.setup();
    const { card } = await openCard();
    await user.click(within(card).getByRole("button", { name: "Flat" }));
    expect(within(card).getByRole("group", { name: /Map of the air/ })).toHaveAttribute(
      "data-mode",
      "flat",
    );
    await user.click(within(card).getByRole("button", { name: "Table" }));
    const table = within(card).getByRole("table", { name: /Air quality around New Delhi/ });
    expect(within(table).getAllByRole("row")).toHaveLength(26); // header + 25 squares
    expect(within(table).getAllByRole("rowheader")[0]).toHaveTextContent("Your area");
    expect(within(card).getByRole("button", { name: "Table" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("lists nearby monitors, numbered like the map, with stale ones marked", async () => {
    const { card } = await openCard();
    // The monitor cards (the legend under the map is a list too).
    const monitors = within(card)
      .getAllByRole("listitem")
      .filter((item) => item.textContent?.includes("PM2.5"));
    expect(monitors[0]).toHaveTextContent("ITO, Delhi - CPCB");
    expect(monitors[0]).toHaveTextContent("PM2.5 212 µg/m³");
    expect(monitors[1]).toHaveTextContent("Data may be out of date");
    expect(within(card).getByText(/official AQI uses a 24-hour average/)).toBeInTheDocument();
  });

  it("explains when monitors are unavailable and when the whole area is the same", async () => {
    server.use(
      http.get(`${API_BASE_URL}/aqi/map`, () => {
        const map = makeAirMap({ stations: [], stations_available: false });
        map.summaries = map.summaries.map((s) => ({ ...s, same_category: true }));
        return HttpResponse.json(map);
      }),
    );
    const { card } = await openCard();
    expect(within(card).getByText("Monitor readings are unavailable right now.")).toBeVisible();
    expect(within(card).getAllByText(/^About the same all around you: /)[0]).toBeVisible();
  });

  it("falls back to the table when the device can't draw the map", async () => {
    unavailable.reason = "webgl";
    renderApp("/");
    const card = await screen.findByRole("region", { name: "Air around you" });
    expect(await within(card).findByText(/can't draw the map/)).toBeInTheDocument();
    expect(within(card).getByRole("table")).toBeInTheDocument();
    unavailable.reason = null;
  });

  it("shows a plain error with Try again when the map data fails", async () => {
    server.use(
      http.get(`${API_BASE_URL}/aqi/map`, () =>
        HttpResponse.json({ error: { code: "data_unavailable" } }, { status: 503 }),
      ),
    );
    renderApp("/");
    const card = await screen.findByRole("region", { name: "Air around you" });
    expect(await within(card).findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("is written in Hindi when Hindi is chosen", async () => {
    await i18n.changeLanguage("hi");
    renderApp("/");
    const card = await screen.findByRole("region", { name: "आपके आसपास की हवा" });
    expect(
      (await within(card).findAllByText(/^हवा उत्तर-पूर्व में सबसे ख़राब दिख रही है/))[0],
    ).toBeInTheDocument();
    await i18n.changeLanguage("en");
  });

  it("loads nothing until the card is near the screen", async () => {
    let requests = 0;
    server.use(
      http.get(`${API_BASE_URL}/aqi/map`, () => {
        requests += 1;
        return HttpResponse.json(makeAirMap());
      }),
    );
    let fire: (near: boolean) => void = () => {};
    class FakeObserver {
      constructor(callback: (entries: { isIntersecting: boolean }[]) => void) {
        fire = (near) => callback([{ isIntersecting: near }]);
      }
      observe() {}
      disconnect() {}
    }
    vi.stubGlobal("IntersectionObserver", FakeObserver);
    renderApp("/");
    const card = await screen.findByRole("region", { name: "Air around you" });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(requests).toBe(0);
    fire(true);
    await within(card).findByRole("group", { name: /Map of the air around/ });
    expect(requests).toBe(1);
    vi.unstubAllGlobals();
  });

  it("starts as a table on a data-saving connection, and flat with reduced motion", async () => {
    vi.stubGlobal("navigator", { ...navigator, connection: { saveData: true } });
    renderApp("/");
    let card = await screen.findByRole("region", { name: "Air around you" });
    expect(await within(card).findByText(/the map loads only when you ask/)).toBeInTheDocument();
    expect(within(card).getByRole("table")).toBeInTheDocument();
    vi.unstubAllGlobals();

    const original = window.matchMedia;
    window.matchMedia = ((query: string) => ({
      matches: query.includes("reduce"),
      media: query,
      addEventListener() {},
      removeEventListener() {},
    })) as unknown as typeof window.matchMedia;
    renderApp("/");
    card = (await screen.findAllByRole("region", { name: "Air around you" })).at(-1) as HTMLElement;
    expect(await within(card).findByRole("group", { name: /Map of the air/ })).toHaveAttribute(
      "data-mode",
      "flat",
    );
    window.matchMedia = original;
  });

  it("offers to try the map again when its tiles fail", async () => {
    unavailable.reason = "tiles";
    const user = userEvent.setup();
    renderApp("/");
    const card = await screen.findByRole("region", { name: "Air around you" });
    expect(await within(card).findByText(/The map couldn't load/)).toBeInTheDocument();
    expect(within(card).getByRole("table")).toBeInTheDocument();
    unavailable.reason = null;
    await user.click(within(card).getByRole("button", { name: "Try the map again" }));
    expect(await within(card).findByRole("group", { name: /Map of the air/ })).toBeInTheDocument();
  });

  it("says so when your own area is the worst, and when the wind is light", async () => {
    server.use(
      http.get(`${API_BASE_URL}/aqi/map`, () => {
        const map = makeAirMap();
        map.summaries = map.summaries.map((s) => ({ ...s, worst: map.center_index }));
        map.wind = map.wind.map((w) => ({ ...w, speed_kmh: 1, towards: null, calm: true }));
        return HttpResponse.json(map);
      }),
    );
    const { card } = await openCard();
    expect(
      within(card).getAllByText(/^Your area has the worst air nearby: about 300/)[0],
    ).toBeInTheDocument();
    expect(within(card).getByText("Light wind: pollution tends to build up")).toBeVisible();
  });

  it("handles a shorter forecast and names the hour once the slider moves", async () => {
    server.use(
      http.get(`${API_BASE_URL}/aqi/map`, () => {
        const map = makeAirMap();
        const keep = 10;
        return HttpResponse.json({
          ...map,
          times: map.times.slice(0, keep),
          summaries: map.summaries.slice(0, keep),
          wind: map.wind.slice(0, keep),
          cells: map.cells.map((c) => ({
            ...c,
            aqi: c.aqi.slice(0, keep),
            category: c.category.slice(0, keep),
          })),
        });
      }),
    );
    const { card } = await openCard();
    const slider = within(card).getByRole("slider", { name: /Time/ });
    expect(slider).toHaveAttribute("max", "9");
    fireEvent.change(slider, { target: { value: "9" } });
    expect(within(card).getAllByText(/^At .+: Air looks worst/)[0]).toBeInTheDocument();
    expect(within(card).queryByText("+1 day")).toBeNull(); // no tick past the data
  });

  it("explains the map covers India", async () => {
    server.use(
      http.get(`${API_BASE_URL}/aqi/map`, () =>
        HttpResponse.json({ error: { code: "outside_coverage" } }, { status: 422 }),
      ),
    );
    renderApp("/");
    const card = await screen.findByRole("region", { name: "Air around you" });
    expect(
      await within(card).findByText("The air map covers places in India."),
    ).toBeInTheDocument();
  });

  it("marks you on the map after Use my location, without ever storing the exact spot", async () => {
    const getCurrentPosition = vi.fn((ok: (p: GeolocationPosition) => void) =>
      ok({ coords: { latitude: 28.6315, longitude: 77.2167 } } as GeolocationPosition),
    );
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    const user = userEvent.setup();
    renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Use my location" }));
    const card = await screen.findByRole("region", { name: "Air around you" });
    const map = await within(card).findByRole("group", { name: /Map of the air/ });
    await waitFor(() => expect(map).toHaveAttribute("data-pin", "you"));
    // ITO monitor (28.63, 77.24) is about 2.3 km east of this point.
    expect(within(card).getByText(/^2\.3 km from you, east ·/)).toBeInTheDocument();
    expect(within(card).getByText(/exact spot is shown only on this device/)).toBeInTheDocument();
    // Only the ~11 km cell centre is remembered, never the exact fix.
    const stored = window.localStorage.getItem("vaayora.location") ?? "";
    expect(stored).toContain('"lat":28.65');
    expect(stored).not.toContain("28.6315");
    expect(stored).not.toContain("here");
    vi.unstubAllGlobals();
    window.localStorage.removeItem("vaayora.location");
  });

  it("offers Show where I am after a reload (the exact spot was not kept)", async () => {
    window.localStorage.setItem(
      "vaayora.location",
      JSON.stringify({ kind: "gps", name: null, lat: 28.65, lon: 77.25 }),
    );
    const { card } = await openCard();
    expect(within(card).getByRole("group", { name: /Map of the air/ })).toHaveAttribute(
      "data-pin",
      "",
    );
    expect(within(card).getByText(/Showing the air around your area/)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Show where I am" })).toBeInTheDocument();
    window.localStorage.removeItem("vaayora.location");
  });

  it("marks a searched place by its name, not as you", async () => {
    window.localStorage.setItem(
      "vaayora.location",
      JSON.stringify({ kind: "search", name: "Noida", region: "UP", lat: 28.57, lon: 77.32 }),
    );
    const { card } = await openCard();
    expect(within(card).getByRole("group", { name: /Map of the air/ })).toHaveAttribute(
      "data-pin",
      "Noida",
    );
    expect(within(card).getAllByText(/ km from Noida, /).length).toBeGreaterThan(0);
    window.localStorage.removeItem("vaayora.location");
  });

  it("offers Show where I am for a saved home, using this device only", async () => {
    familyStore.home = { label: "Pune", grid_cell: "185_738", lat: 18.55, lon: 73.85 };
    const getCurrentPosition = vi.fn((ok: (p: GeolocationPosition) => void) =>
      ok({ coords: { latitude: 18.5204, longitude: 73.8567 } } as GeolocationPosition),
    );
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    const user = userEvent.setup();
    renderApp("/", authState("signedIn"));
    const card = await screen.findByRole("region", { name: "Air around you" });
    expect(await within(card).findByText(/saved home area \(approximate\)/)).toBeVisible();
    const map = within(card).getByRole("group", { name: /Map of the air/ });
    expect(map).toHaveAttribute("data-pin", "");
    await user.click(within(card).getByRole("button", { name: "Show where I am" }));
    expect(map).toHaveAttribute("data-pin", "you");
    expect(getCurrentPosition).toHaveBeenCalledTimes(1);
    expect(within(card).queryByRole("button", { name: "Show where I am" })).toBeNull();
    vi.unstubAllGlobals();
  });
});
