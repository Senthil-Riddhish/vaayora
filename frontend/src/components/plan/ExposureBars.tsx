import { useTranslation } from "react-i18next";

import type { MemberPlan } from "../../lib/api";
import { formatNumber } from "../../lib/format";

/** Smoke breathed on a usual day vs following the plan (numbers from the API, drawn to scale). */
export function ExposureBars({ plan }: { plan: MemberPlan }) {
  const { t } = useTranslation();
  const exposure = plan.exposure;
  const rows =
    exposure && exposure.usual_ug > 0
      ? [
          { label: t("memberPlan.exposureUsual"), ug: exposure.usual_ug, shade: "bg-muted" },
          { label: t("memberPlan.exposurePlan"), ug: exposure.planned_ug, shade: "bg-ink" },
        ]
      : [];

  return (
    <section aria-labelledby="plan-exposure" className="border-t border-hairline pt-8">
      <h2 id="plan-exposure" className="text-display-sm text-ink">
        {t("memberPlan.exposureTitle")}
      </h2>
      <p className="mt-4 max-w-[70ch] text-body-md text-body">
        {!exposure
          ? t("memberPlan.exposureNone")
          : exposure.avoided_pct === 0
            ? t("memberPlan.exposureZero")
            : t("memberPlan.exposure", {
                pct: formatNumber(exposure.avoided_pct),
                ug: formatNumber(exposure.avoided_ug),
              })}
      </p>
      {rows.length && exposure ? (
        <ul className="mt-4 flex max-w-xl flex-col gap-3">
          {rows.map((row) => (
            <li key={row.label} className="flex flex-col gap-1">
              <div className="flex justify-between gap-4 text-body-sm">
                <span className="text-ink">{row.label}</span>
                <span className="text-body">
                  {t("memberPlan.exposureUg", { ug: formatNumber(row.ug) })}
                </span>
              </div>
              <div aria-hidden="true" className="h-3 rounded-full bg-surface-strong">
                <div
                  className={`h-3 rounded-full ${row.shade}`}
                  style={{ width: `${Math.min(100, (row.ug / exposure.usual_ug) * 100)}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      ) : null}
      {exposure ? (
        <p className="mt-2 text-caption-sm text-muted">{t("memberPlan.exposureNote")}</p>
      ) : null}
    </section>
  );
}
