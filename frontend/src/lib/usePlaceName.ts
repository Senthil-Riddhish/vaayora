import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { api } from "./api";
import { currentLanguage } from "../i18n";
import { placeName, type LocationChoice } from "./location";

const DAY_MS = 24 * 60 * 60_000;

/**
 * Display name for a location. A GPS location has no name of its own, so the backend looks up
 * the town for its ~11 km grid cell (only the cell centre is sent) and we show "Near <town>".
 * While loading, or if no name is known, it stays "Near you".
 */
export function usePlaceName(location: LocationChoice): string {
  const { t } = useTranslation();
  const lang = currentLanguage();
  const isGps = location.kind === "gps";
  const nearby = useQuery({
    queryKey: ["nearby", lang, location.lat.toFixed(2), location.lon.toFixed(2)],
    queryFn: ({ signal }) => api.reversePlace(location.lat, location.lon, lang, signal),
    enabled: isGps,
    staleTime: DAY_MS,
    gcTime: DAY_MS,
    retry: false,
  });
  const place = isGps ? nearby.data?.place : null;
  if (!place) return placeName(location, t);
  const full = place.region ? `${place.name}, ${place.region}` : place.name;
  return t("location.nearPlace", { place: full });
}
