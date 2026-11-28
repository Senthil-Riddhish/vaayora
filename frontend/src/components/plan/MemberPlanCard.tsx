import { Clock, Footprints, Shield } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import type { MemberPlan } from "../../lib/api";
import { formatHour } from "../../lib/format";
import { ButtonLink } from "../ui/Button";
import { RiskBadge } from "./RiskBadge";

/** Short plan for one person on the Dashboard: risk, outdoor, mask, best time, link to more. */
export function MemberPlanCard({ plan, timeZone }: { plan: MemberPlan; timeZone: string }) {
  const { t } = useTranslation();
  const nameId = useId();
  const best = plan.best_window;
  const windowText = best
    ? t("plans.bestTime", {
        start: formatHour(best.start, timeZone),
        end: formatHour(best.end, timeZone),
      })
    : plan.no_window_reason === "past"
      ? t("plans.noWindowPast")
      : t("plans.noWindowData");

  return (
    <article
      aria-labelledby={nameId}
      className="flex h-full flex-col rounded-md border border-hairline bg-canvas p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id={nameId} className="break-words text-title-md text-ink">
          {plan.nickname}
        </h3>
        <RiskBadge risk={plan.max_risk} />
      </div>
      <ul className="mt-5 flex flex-col gap-3 text-body-sm text-body">
        {plan.outdoor ? (
          <li className="flex items-start gap-2">
            <Footprints
              aria-hidden="true"
              className="mt-0.5 size-4 shrink-0 text-muted"
              strokeWidth={1.75}
            />
            {plan.outdoor_scope === "best_window"
              ? t(`outdoorWindow.${plan.outdoor}`)
              : t(`outdoor.${plan.outdoor}`)}
          </li>
        ) : null}
        <li className="flex items-start gap-2">
          <Clock
            aria-hidden="true"
            className="mt-0.5 size-4 shrink-0 text-muted"
            strokeWidth={1.75}
          />
          {windowText}
        </li>
        <li className="flex items-start gap-2">
          <Shield
            aria-hidden="true"
            className="mt-0.5 size-4 shrink-0 text-muted"
            strokeWidth={1.75}
          />
          <span>
            {t(`maskAdvice.${plan.mask}`)}
            {plan.mask_caution ? (
              <span className="mt-1 block text-caption-sm text-muted">
                {t("maskAdvice.caution")}
              </span>
            ) : null}
          </span>
        </li>
      </ul>
      <div className="mt-auto pt-6">
        <ButtonLink
          to={`/family/${encodeURIComponent(plan.member_id)}/plan`}
          variant="secondary"
          size="sm"
          aria-label={t("plans.seePlanFor", { name: plan.nickname })}
        >
          {t("plans.seePlan")}
        </ButtonLink>
      </div>
    </article>
  );
}
