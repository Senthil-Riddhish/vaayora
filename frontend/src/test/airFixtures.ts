import type { AqiReading, Forecast, HourlyAqi, Place } from "../lib/api";

/** API responses shaped exactly like the backend's (types are generated from its schema). */

const START = Date.UTC(2026, 10, 27, 4, 30); // 10:00 IST

export function makeReading(overrides: Partial<AqiReading> = {}): AqiReading {
  return {
    aqi: 310,
    category: "very_poor",
    dominant_pollutant: "pm2_5",
    pollutants: [
      { pollutant: "pm2_5", concentration: 133.01, unit: "ugm3", sub_index: 310 },
      { pollutant: "pm10", concentration: 202.48, unit: "ugm3", sub_index: 168 },
      { pollutant: "co", concentration: 1.9, unit: "mgm3", sub_index: 95 },
      { pollutant: "o3", concentration: 86.34, unit: "ugm3", sub_index: 86 },
    ],
    source: "openaq",
    station_name: "ITO, New Delhi - CPCB",
    station_distance_km: 2.5,
    observed_at: new Date(Date.now() - 12 * 60_000).toISOString(),
    is_stale: false,
    grid_cell: "286_772",
    weather: { temperature_c: 12.5, wind_kmh: 3, boundary_layer_m: 150 },
    why_today: ["poor_ventilation"],
    ...overrides,
  };
}

export function makeForecast(overrides: Partial<Forecast> = {}): Forecast {
  const hours: HourlyAqi[] = Array.from({ length: 72 }, (_, i) => {
    const aqi = i % 24 === 6 || i % 24 === 7 ? 162 : 360;
    return {
      time: new Date(START + i * 3_600_000).toISOString(),
      aqi,
      category: aqi === 162 ? "moderate" : "very_poor",
      dominant_pollutant: "pm2_5",
    };
  });
  const hour = (i: number) => new Date(START + i * 3_600_000).toISOString();
  return {
    grid_cell: "286_772",
    timezone: "Asia/Kolkata",
    utc_offset_seconds: 19800,
    source: "open_meteo",
    method: "hourly_estimate",
    fetched_at: hour(0),
    is_stale: false,
    hours,
    weather: [],
    days: [
      {
        date: "2026-11-27",
        max_aqi: 360,
        max_category: "very_poor",
        best_window: { start: hour(6), end: hour(8), mean_aqi: 162, category: "moderate" },
      },
      {
        date: "2026-11-28",
        max_aqi: 404,
        max_category: "severe",
        best_window: { start: hour(29), end: hour(31), mean_aqi: 232, category: "poor" },
      },
    ],
    ...overrides,
  };
}

export const PLACES: Place[] = [
  {
    name: "Mumbai",
    admin1: "Maharashtra",
    country: "India",
    country_code: "IN",
    lat: 19.07,
    lon: 72.88,
  },
  {
    name: "Mumbra",
    admin1: "Maharashtra",
    country: "India",
    country_code: "IN",
    lat: 19.17,
    lon: 73.02,
  },
];
