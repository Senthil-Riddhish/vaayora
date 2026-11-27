import {
  Frown,
  Meh,
  OctagonAlert,
  Siren,
  Smile,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";

import type { Category } from "../../lib/api";

/** CPCB category → swatch class, raw colour (for chart bars) and a distinct line icon. */
export const AQI_STYLE: Record<Category, { swatch: string; color: string; icon: LucideIcon }> = {
  good: { swatch: "bg-aqi-good", color: "var(--color-aqi-good)", icon: Smile },
  satisfactory: {
    swatch: "bg-aqi-satisfactory",
    color: "var(--color-aqi-satisfactory)",
    icon: Meh,
  },
  moderate: { swatch: "bg-aqi-moderate", color: "var(--color-aqi-moderate)", icon: Frown },
  poor: { swatch: "bg-aqi-poor", color: "var(--color-aqi-poor)", icon: TriangleAlert },
  very_poor: {
    swatch: "bg-aqi-very-poor",
    color: "var(--color-aqi-very-poor)",
    icon: OctagonAlert,
  },
  severe: { swatch: "bg-aqi-severe", color: "var(--color-aqi-severe)", icon: Siren },
};
