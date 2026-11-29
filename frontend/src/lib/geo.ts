import type { Direction } from "./api";

/**
 * Distance and direction between two points, for showing "2.1 km from you, to the south" next
 * to a monitor. Runs only in the browser, on the exact position the browser already has; the
 * exact position is never sent anywhere (the API only ever receives the ~11 km grid cell).
 */
const EARTH_KM = 6371;
const DIRECTIONS: Direction[] = ["n", "ne", "e", "se", "s", "sw", "w", "nw"];

export interface Point {
  lat: number;
  lon: number;
}

const rad = (deg: number) => (deg * Math.PI) / 180;

export function distanceKm(a: Point, b: Point): number {
  const dLat = rad(b.lat - a.lat);
  const dLon = rad(b.lon - a.lon);
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_KM * Math.asin(Math.sqrt(h));
}

/** 8-point compass direction from a to b; null when closer than 100 m. */
export function directionTo(a: Point, b: Point): Direction | null {
  if (distanceKm(a, b) < 0.1) return null;
  const y = Math.sin(rad(b.lon - a.lon)) * Math.cos(rad(b.lat));
  const x =
    Math.cos(rad(a.lat)) * Math.sin(rad(b.lat)) -
    Math.sin(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.cos(rad(b.lon - a.lon));
  const bearing = ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
  return DIRECTIONS[Math.round(bearing / 45) % 8] ?? "n";
}
