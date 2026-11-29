import type { TFunction } from "i18next";
import { useCallback, useState } from "react";

/**
 * The place whose air is shown. Kept ONLY in this browser (localStorage) for guests;
 * never sent anywhere except to our backend, which rounds it to a ~11 km grid cell.
 */
export interface LocationChoice {
  kind: "default" | "search" | "gps";
  /** Display name; null for GPS (shown as "Near you"). */
  name: string | null;
  region?: string | null;
  lat: number;
  lon: number;
  /** GPS only: the exact fix, for the "You are here" pin. Kept in memory for this visit only:
   * never written to storage and never sent (lat/lon above are the ~11 km cell centre). */
  here?: { lat: number; lon: number };
}

export const DEFAULT_LOCATION: LocationChoice = {
  kind: "default",
  name: "New Delhi",
  region: "Delhi",
  lat: 28.6139,
  lon: 77.209,
};

const STORAGE_KEY = "vaayora.location";

function isLocation(value: unknown): value is LocationChoice {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    (v.kind === "default" || v.kind === "search" || v.kind === "gps") &&
    (typeof v.name === "string" || v.name === null) &&
    typeof v.lat === "number" &&
    typeof v.lon === "number" &&
    Math.abs(v.lat) <= 90 &&
    Math.abs(v.lon) <= 180
  );
}

export function readStoredLocation(): LocationChoice {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return isLocation(parsed) ? parsed : DEFAULT_LOCATION;
  } catch {
    return DEFAULT_LOCATION;
  }
}

export function useLocationChoice() {
  const [location, setLocationState] = useState<LocationChoice>(readStoredLocation);
  const setLocation = useCallback((next: LocationChoice) => {
    setLocationState(next);
    try {
      const { here: _exact, ...stored } = next; // the exact point is never stored
      void _exact;
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
    } catch {
      // storage blocked (private mode): the choice lasts for this visit only
    }
  }, []);
  return { location, setLocation };
}

export type GpsError = "denied" | "unavailable";

/** Ask the browser for the current position (only ever called from a user tap). */
export function getGpsPosition(): Promise<{ lat: number; lon: number }> {
  return new Promise((resolve, reject: (reason: GpsError) => void) => {
    if (!("geolocation" in navigator)) {
      reject("unavailable");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => resolve({ lat: position.coords.latitude, lon: position.coords.longitude }),
      (error) => reject(error.code === error.PERMISSION_DENIED ? "denied" : "unavailable"),
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 5 * 60_000 },
    );
  });
}

/** Name to show: the default city is translated; GPS shows "Near you"; searched names as given. */
export function placeName(location: LocationChoice, t: TFunction): string {
  if (location.kind === "default") return t("location.defaultPlace");
  return location.name ?? t("location.nearYou");
}

/** Label saved with a home area: the place name, or null for GPS ("near you" at display). */
export function storedLabel(location: LocationChoice): string | null {
  return location.kind === "gps" ? null : location.name;
}

/** A saved home area as a location choice (GPS homes have no label). */
export function homeChoice(home: {
  label?: string | null;
  lat: number;
  lon: number;
}): LocationChoice {
  return home.label
    ? { kind: "search", name: home.label, lat: home.lat, lon: home.lon }
    : { kind: "gps", name: null, lat: home.lat, lon: home.lon };
}

const CELL_DEG = 0.1;

/**
 * Centre of the ~11 km grid cell containing a point; same rule as the backend's
 * compute/grid.py, so the backend maps it back to the same cell. Privacy rounding only.
 */
export function cellCenter(lat: number, lon: number): { lat: number; lon: number } {
  const latIndex = Math.min(Math.floor(lat / CELL_DEG + 1e-9), 899);
  const lonIndex = Math.min(Math.floor(lon / CELL_DEG + 1e-9), 1799);
  return {
    lat: Math.round((latIndex + 0.5) * CELL_DEG * 100) / 100,
    lon: Math.round((lonIndex + 0.5) * CELL_DEG * 100) / 100,
  };
}
