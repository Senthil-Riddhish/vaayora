import { useTranslation } from "react-i18next";

import type { MemberPlan, PlanStory } from "../../lib/api";
import { formatHour, formatWeekday } from "../../lib/format";
import { AiText } from "./AiText";
import { RiskBadge } from "./RiskBadge";

/** This person's next days: their highest risk and, while the forecast is reliable, the best
 * window. Later days are marked "less certain" and show the risk only. */
export function OutlookStrip({
  plan,
  timeZone,
  story,
}: {
  plan: MemberPlan;
  timeZone: string;
  story: PlanStory | null;
}) {
  const { t } = useTranslation();
  const days = (plan.outlook ?? []).slice(1);
  if (!days.length) return null;
  const anyUncertain = days.some((d) => d.less_certain);
  return (
    <section aria-labelledby="plan-outlook" className="border-t border-hairline pt-8">
      <h2 id="plan-outlook" className="text-display-sm text-ink">
        {t("memberPlan.outlookTitle")}
      </h2>
      {story?.next_days ? (
        <AiText text={story.next_days} className="mt-2 max-w-[60ch] text-body-md text-body" />
      ) : null}
      <ul className="mt-4 grid grid-cols-1 gap-3 min-[400px]:grid-cols-2 tablet:grid-cols-4">
        {days.map((day) => (
          <li key={day.date} className="flex flex-col gap-2 rounded-md border border-hairline p-4">
            <span className="text-title-md text-ink">{formatWeekday(day.date)}</span>
            <RiskBadge risk={day.max_risk} />
            <span className="text-body-sm text-body">
              {day.best_window
                ? t("memberPlan.outlookBest", {
                    start: formatHour(day.best_window.start, timeZone),
                    end: formatHour(day.best_window.end, timeZone),
                  })
                : day.less_certain
                  ? t("memberPlan.outlookLessCertain")
                  : t("plans.noWindowData")}
            </span>
          </li>
        ))}
      </ul>
      {anyUncertain ? (
        <p className="mt-2 text-caption-sm text-muted">{t("memberPlan.outlookNote")}</p>
      ) : null}
    </section>
  );
}
