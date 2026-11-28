import { CircleAlert, CircleCheck, OctagonAlert, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { RiskLevel } from "../../lib/api";

/** Neutral shades for risk in charts and legends (darker = higher); never the only cue. */
export const RISK_SHADE: Record<RiskLevel, string> = {
  low: "bg-border-strong",
  moderate: "bg-muted-soft",
  high: "bg-muted",
  very_high: "bg-ink",
};

const ICONS = {
  low: CircleCheck,
  moderate: CircleAlert,
  high: TriangleAlert,
  very_high: OctagonAlert,
} as const;

/** Risk as icon + word (never colour alone); the strongest level is filled for emphasis. */
export function RiskBadge({ risk }: { risk: RiskLevel | null | undefined }) {
  const { t } = useTranslation();
  if (!risk) {
    return <span className="text-body-sm text-muted">{t("risk.unknown")}</span>;
  }
  const Icon = ICONS[risk];
  const strong = risk === "very_high";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-caption ${
        strong ? "border-ink bg-ink text-canvas" : "border-hairline text-ink"
      }`}
    >
      <Icon aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.75} />
      {t(`risk.${risk}`)}
    </span>
  );
}
