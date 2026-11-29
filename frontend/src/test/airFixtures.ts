import type {
  AirMap,
  Category,
  Direction,
  AqiReading,
  Forecast,
  HourlyAqi,
  Place,
} from "../lib/api";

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

const DIRS: (Direction | null)[][] = [
  ["sw", "sw", "s", "se", "se"],
  ["sw", "sw", "s", "se", "se"],
  ["w", "w", null, "e", "e"],
  ["nw", "nw", "n", "ne", "ne"],
  ["nw", "nw", "n", "ne", "ne"],
];

function categoryOf(aqi: number): Category {
  if (aqi <= 50) return "good";
  if (aqi <= 100) return "satisfactory";
  if (aqi <= 200) return "moderate";
  if (aqi <= 300) return "poor";
  if (aqi <= 400) return "very_poor";
  return "severe";
}

/** A 5 x 5 block around New Delhi: smog thickest to the north-east, easing over the day. */
export function makeAirMap(overrides: Partial<AirMap> = {}): AirMap {
  const hours = 72;
  const times = Array.from({ length: hours }, (_, i) =>
    new Date(START + i * 3_600_000).toISOString().replace(".000", ""),
  );
  const cells = [];
  for (let row = -2; row <= 2; row++) {
    for (let col = -2; col <= 2; col++) {
      const south = 28.6 + row * 0.1;
      const west = 77.2 + col * 0.1;
      const aqi = times.map((_, h) =>
        Math.round(300 + row * 35 + col * 25 - 60 * Math.sin((h / 24) * Math.PI)),
      );
      cells.push({
        grid_cell: `${286 + row}_${772 + col}`,
        lat: Math.round((south + 0.05) * 100) / 100,
        lon: Math.round((west + 0.05) * 100) / 100,
        bounds: [
          Math.round(south * 10) / 10,
          Math.round(west * 10) / 10,
          Math.round((south + 0.1) * 10) / 10,
          Math.round((west + 0.1) * 10) / 10,
        ] as [number, number, number, number],
        row,
        col,
        direction: DIRS[row + 2]?.[col + 2] ?? null,
        distance_km: Math.round(Math.hypot(row * 11.1, col * 9.8) * 10) / 10,
        aqi,
        category: aqi.map(categoryOf),
      });
    }
  }
  return {
    center_cell: "286_772",
    center_index: 12,
    timezone: "Asia/Kolkata",
    utc_offset_seconds: 19800,
    times,
    cells,
    summaries: times.map(() => ({ worst: 24, cleanest: 0, same_category: false })),
    wind: times.map((time) => ({
      time,
      speed_kmh: 6,
      from_deg: 315,
      towards: "se" as const,
      calm: false,
    })),
    stations: [
      {
        id: 1,
        name: "ITO, Delhi - CPCB",
        lat: 28.63,
        lon: 77.24,
        distance_km: 2.6,
        direction: "s",
        pm25_ugm3: 212.4,
        observed_at: new Date(START - 20 * 60_000).toISOString().replace(".000", ""),
        is_stale: false,
      },
      {
        id: 2,
        name: "Anand Vihar - DPCC",
        lat: 28.65,
        lon: 77.32,
        distance_km: 7.1,
        direction: "e",
        pm25_ugm3: 268.0,
        observed_at: new Date(START - 4 * 3_600_000).toISOString().replace(".000", ""),
        is_stale: true,
      },
    ],
    stations_available: true,
    model_detail_km: 44,
    source: "open_meteo",
    method: "hourly_estimate",
    station_source: "openaq",
    fetched_at: new Date(START).toISOString().replace(".000", ""),
    is_stale: false,
    ...overrides,
  };
}
