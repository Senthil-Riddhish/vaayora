import type { TFunction } from "i18next";

import type { AgeBand, RoutineAdvice } from "../../lib/api";
import { formatHour } from "../../lib/format";

/** Age groups for whom the plan is written to the person looking after them. */
export const CAREGIVER_BANDS: AgeBand[] = ["0_5", "6_12", "13_17", "60_plus"];

export const INDOOR_KINDS = new Set(["school", "office"]);

/** What to do about one part of the day, as plain text (the decision itself comes from the API). */
export function routineActionText(item: RoutineAdvice, timeZone: string, t: TFunction): string {
  if (item.action === "move" && item.move_to) {
    const values = {
      start: formatHour(item.move_to.start, timeZone),
      end: formatHour(item.move_to.end, timeZone),
    };
    return t(item.keep_short ? "routine.action.moveShort" : "routine.action.move", values);
  }
  if (item.action === "fixed") {
    if (INDOOR_KINDS.has(item.kind)) return t("routine.action.fixedIndoor");
    return t(`routine.action.travel.${item.travel_mask ?? "unknown"}`);
  }
  return t(`routine.action.${item.action === "move" ? "keep" : item.action}`);
}
