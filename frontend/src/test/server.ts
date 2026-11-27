import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

import { API_BASE_URL } from "../lib/api";
import { PLACES, makeForecast, makeReading } from "./airFixtures";

/** Default happy-path API; tests override per case with `server.use(...)`. */
export const handlers = [
  http.get(`${API_BASE_URL}/aqi/current`, () => HttpResponse.json(makeReading())),
  http.get(`${API_BASE_URL}/aqi/forecast`, () => HttpResponse.json(makeForecast())),
  http.get(`${API_BASE_URL}/geo/search`, ({ request }) => {
    const q = new URL(request.url).searchParams.get("q")?.toLowerCase() ?? "";
    return HttpResponse.json(PLACES.filter((p) => p.name.toLowerCase().startsWith(q.slice(0, 3))));
  }),
];

export const server = setupServer(...handlers);
