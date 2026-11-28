import { Clock, Pencil, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import type { Member, MemberPlan, PlanDay, PlanStory } from "../../lib/api";
import { formatHour } from "../../lib/format";
import { useDurationLabel } from "../family/RoutineEditor";
import { CAREGIVER_BANDS } from "./planText";
import { RiskBadge } from "./RiskBadge";

interface Props {
  plan: MemberPlan;
  member: Member | undefined;
  day: PlanDay;
  timeZone: string;
  story: PlanStory | null;
}

/**
 * The top of a member's plan: risk and the best time out as the focal point, one sentence for
 * the day (AI-written when available, otherwise from the plan's codes), what the plan is based
 * on, and the fixed inhaler reminder from code.
 */
export function PlanSummary({ plan, member, day, timeZone, story }: Props) {
  const { t } = useTranslation();
  const duration = useDurationLabel();
  const name = plan.nickname;
  const best = plan.best_window;
  const outdoor = plan.outdoor
    ? t(
        plan.outdoor_scope === "best_window"
          ? `outdoorWindow.${plan.outdoor}`
          : `outdoor.${plan.outdoor}`,
      )
    : "";
  const ruleBrief = [
    t("memberPlan.briefRule", {
      risk: t(`risk.${plan.max_risk ?? "unknown"}`),
      name,
      when: t(`forecast.${day}`),
    }),
    outdoor ? `${outdoor}.` : "",
  ]
    .filter(Boolean)
    .join(" ");
  const brief = story?.brief ?? ruleBrief;
  const caregiver = CAREGIVER_BANDS.includes(plan.age_band);

  const chips: string[] = [t(`ageBand.${plan.age_band}`)];
  if (member) {
    for (const c of member.conditions) chips.push(t(`condition.${c}`));
    if (member.reliever_inhaler) chips.push(t("memberPlan.chipInhaler"));
    if (member.breathless_easily) chips.push(t("memberPlan.chipBreathless"));
    if (member.commute_mode !== "none" && member.commute_minutes > 0) {
      chips.push(
        t("memberPlan.chipTravel", {
          mode: t(`commute.${member.commute_mode}`),
          time: duration(member.commute_minutes),
        }),
      );
    }
  }

  return (
    <section aria-labelledby="plan-summary" className="rounded-md border border-hairline p-6">
      <h2 id="plan-summary" className="sr-only">
        {t("memberPlan.summaryTitle")}
      </h2>
      <div className="flex flex-col gap-6 tablet:flex-row tablet:items-start tablet:justify-between">
        <div className="flex min-w-0 flex-col gap-3">
          <RiskBadge risk={plan.max_risk} />
          <p className="max-w-[60ch] text-body-md text-ink">{brief}</p>
          <p className="flex min-h-5 flex-wrap items-center gap-x-2 gap-y-1 text-caption-sm text-muted">
            {story?.brief ? (
              <>
                <Sparkles aria-hidden="true" className="size-3.5" strokeWidth={1.75} />
                <span>{t("memberPlan.aiLabel")}</span>
                <span aria-hidden="true">·</span>
                <Link to="/settings" className="text-ink underline underline-offset-4">
                  {t("memberPlan.aiOff")}
                </Link>
              </>
            ) : (
              <span>{t("memberPlan.ruleLabel")}</span>
            )}
          </p>
        </div>
        <div className="flex shrink-0 flex-col gap-1 tablet:items-end tablet:text-right">
          <span className="flex items-center gap-1.5 text-caption text-muted">
            <Clock aria-hidden="true" className="size-4" strokeWidth={1.75} />
            {t("memberPlan.bestTimeLabel")}
          </span>
          <span className="text-display-lg text-ink">
            {best
              ? `${formatHour(best.start, timeZone)}–${formatHour(best.end, timeZone)}`
              : plan.no_window_reason === "past"
                ? t("plans.noWindowPast")
                : t("plans.noWindowData")}
          </span>
        </div>
      </div>

      {plan.inhaler_reminder ? (
        <div className="mt-6 rounded-sm bg-surface-soft p-4 text-body-sm text-ink">
          <p>
            {caregiver ? t("memberPlan.inhalerCaregiver", { name }) : t("memberPlan.inhalerSelf")}
          </p>
          <p className="mt-1 text-body">{t("memberPlan.inhalerDoctor")}</p>
        </div>
      ) : null}

      <div className="mt-6 flex flex-col gap-3 border-t border-hairline-soft pt-4 tablet:flex-row tablet:items-center tablet:justify-between">
        <div className="min-w-0">
          <h3 className="text-caption text-muted">{t("memberPlan.whyChips")}</h3>
          <ul className="mt-2 flex flex-wrap gap-2">
            {chips.map((chip) => (
              <li
                key={chip}
                className="rounded-full border border-hairline px-3 py-1 text-caption text-ink"
              >
                {chip}
              </li>
            ))}
          </ul>
        </div>
        <Link
          to={`/family?edit=${encodeURIComponent(plan.member_id)}`}
          className="inline-flex min-h-11 shrink-0 items-center gap-2 text-body-sm text-ink underline-offset-4 hover:underline"
        >
          <Pencil aria-hidden="true" className="size-4" strokeWidth={1.75} />
          {t("memberPlan.editProfile", { name })}
        </Link>
      </div>
    </section>
  );
}
