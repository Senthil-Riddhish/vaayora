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
export type Place = Schemas["Place"];
export type PollutantValue = Schemas["PollutantValue"];
export type Category = AqiReading["category"];
export type Pollutant = AqiReading["dominant_pollutant"];
export type WhyCode = NonNullable<AqiReading["why_today"]>[number];

/** Error codes the UI knows how to explain (anything else becomes "generic"). */
export type ApiErrorCode = "air_data_unavailable" | "rate_limited" | "network" | "generic";

export class ApiError extends Error {
  constructor(
    readonly code: ApiErrorCode,
    readonly status: number,
  ) {
    super(code);
    this.name = "ApiError";
  }
}

const KNOWN_CODES = new Set<ApiErrorCode>(["air_data_unavailable", "rate_limited"]);

// Dev falls back to the local API; a production build without the variable calls the same
// origin (and fails visibly) instead of silently calling localhost.
export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "")
).replace(/\/$/, "");

async function getJson<T>(path: string, params: Record<string, string>, signal?: AbortSignal) {
  const url = `${API_BASE_URL}${path}?${new URLSearchParams(params).toString()}`;
  let response: Response;
  try {
    response = await fetch(url, {
      headers: { Accept: "application/json" },
      signal: signal ?? null,
    });
  } catch (error) {
    if (signal?.aborted) throw error; // cancelled on purpose (e.g. location changed)
    throw new ApiError("network", 0);
  }
  if (!response.ok) {
    let code: ApiErrorCode = "generic";
    try {
      const body = (await response.json()) as { error?: { code?: string } };
      const received = body.error?.code as ApiErrorCode | undefined;
      if (received && KNOWN_CODES.has(received)) code = received;
    } catch {
      // non-JSON error body; keep "generic"
    }
    throw new ApiError(code, response.status);
  }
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
  current: (lat: number, lon: number, signal?: AbortSignal) =>
    getJson<AqiReading>("/aqi/current", coords(lat, lon), signal),
  forecast: (lat: number, lon: number, signal?: AbortSignal) =>
    getJson<Forecast>("/aqi/forecast", coords(lat, lon), signal),
  searchPlaces: (q: string, lang: "en" | "hi", signal?: AbortSignal) =>
    getJson<Place[]>("/geo/search", { q, lang }, signal),
};
