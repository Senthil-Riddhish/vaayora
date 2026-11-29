import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

import { API_BASE_URL } from "../lib/api";
import { PLACES, makeAirMap, makeForecast, makeReading } from "./airFixtures";
import { familyHandlers, resetFamilyStore } from "./familyFixtures";
import { planHandlers, resetPlanStore } from "./planFixtures";
import { chatHandlers, resetChatStore } from "./chatFixtures";

export { resetChatStore, resetFamilyStore, resetPlanStore };

/** Default happy-path API; tests override per case with `server.use(...)`. */
export const handlers = [
  http.get(`${API_BASE_URL}/health`, () => HttpResponse.json({ status: "ok", version: "test" })),
  http.get(`${API_BASE_URL}/aqi/current`, () => HttpResponse.json(makeReading())),
  http.get(`${API_BASE_URL}/aqi/forecast`, () => HttpResponse.json(makeForecast())),
  http.get(`${API_BASE_URL}/aqi/map`, () => HttpResponse.json(makeAirMap())),
  http.get(`${API_BASE_URL}/geo/search`, ({ request }) => {
    const q = new URL(request.url).searchParams.get("q")?.toLowerCase() ?? "";
    return HttpResponse.json(PLACES.filter((p) => p.name.toLowerCase().startsWith(q.slice(0, 3))));
  }),
  http.get(`${API_BASE_URL}/geo/reverse`, () =>
    HttpResponse.json({
      place: null,
      grid_cell: "x",
      source: "OpenStreetMap",
      attribution: "© OpenStreetMap contributors",
    }),
  ),
  ...familyHandlers,
  ...planHandlers,
  ...chatHandlers,
];

export const server = setupServer(...handlers);
