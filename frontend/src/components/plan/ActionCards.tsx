import { Bus, ChevronDown, Footprints, House, Shield, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type { MemberPlan, PlanStory } from "../../lib/api";
import { formatHour } from "../../lib/format";
import { ButtonLink } from "../ui/Button";

type WhyKey = "going_out" | "mask" | "home" | "travel";

function Card({
  id,
  icon: Icon,
  title,
  why,
  whyFromAi,
  children,
}: {
  id: string;
  icon: LucideIcon;
  title: string;
  why: string | null;
  whyFromAi: boolean;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <section aria-labelledby={id} className="flex flex-col rounded-md border border-hairline p-6">
      <h3 id={id} className="flex items-center gap-2 text-title-md text-ink">
        <Icon aria-hidden="true" className="size-5 shrink-0" strokeWidth={1.75} />
        {title}
      </h3>
      <div className="mt-4 flex flex-col gap-2 text-body-md text-body">{children}</div>
      {why ? (
        <details className="group mt-4 border-t border-hairline-soft pt-3">
          <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1.5 text-button-sm text-ink underline underline-offset-4 [&::-webkit-details-marker]:hidden">
            <span aria-hidden="true">{t("memberPlan.why")}</span>
            <span className="sr-only">{t("memberPlan.whyFor", { title })}</span>
            <ChevronDown
              aria-hidden="true"
              className="size-4 transition-transform duration-150 group-open:rotate-180 motion-reduce:transition-none"
              strokeWidth={1.75}
            />
          </summary>
          <p className="max-w-[60ch] text-body-sm text-body">{why}</p>
          {whyFromAi ? (
            <p className="mt-1 text-caption-sm text-muted">{t("memberPlan.aiLabel")}</p>
          ) : null}
        </details>
      ) : null}
    </section>
  );
}

function Lines({ items }: { items: string[] }) {
  return (
    <ul className="flex max-w-[60ch] list-disc flex-col gap-2 pl-5">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

/** What to do today, one card per area, each with its "Why?" (AI-written when available). */
export function ActionCards({
  plan,
  timeZone,
  story,
}: {
  plan: MemberPlan;
  timeZone: string;
  story: PlanStory | null;
}) {
  const { t } = useTranslation();
  const time = (iso: string) => formatHour(iso, timeZone);
  const best = plan.best_window;
  const peak = plan.peak_window;
  const name = plan.nickname;
  const why = (key: WhyKey, rule: string | null) => {
    const ai = story?.why?.[key];
    return { why: ai ?? rule, whyFromAi: Boolean(ai) };
  };

  const goingOut: string[] = [];
  if (plan.outdoor) {
    goingOut.push(
      plan.outdoor_scope === "best_window"
        ? t(`outdoorWindow.${plan.outdoor}`)
        : t(`outdoor.${plan.outdoor}`),
    );
  }
  goingOut.push(
    best
      ? t("plans.bestTime", { start: time(best.start), end: time(best.end) })
      : plan.no_window_reason === "past"
        ? t("plans.noWindowPast")
        : t("plans.noWindowData"),
  );
  if (peak)
    goingOut.push(t("memberPlan.peakWindow", { start: time(peak.start), end: time(peak.end) }));

  const mask = [t(`maskAdvice.${plan.mask}`)];
  if (plan.mask_caution) mask.push(t("maskAdvice.caution"));
  if (plan.mask_upgrade) mask.push(t("maskAdvice.upgrade"));

  const home = plan.indoor.flatMap((tip) => {
    if (tip === "windows_closed_peak") {
      return peak
        ? [t("indoor.windows_closed_peak", { start: time(peak.start), end: time(peak.end) })]
        : [t("indoor.windows_closed")];
    }
    if (tip === "air_out_in_best_window") {
      return best
        ? [t("indoor.air_out_in_best_window", { start: time(best.start), end: time(best.end) })]
        : [];
    }
    return [t(`indoor.${tip}`)];
  });
  if (plan.purifier) {
    home.push(t("memberPlan.purifierLine", { minutes: plan.purifier.minutes_to_clean }));
    if (plan.purifier.rating === "undersized") home.push(t("memberPlan.purifierSmall"));
  }

  const travel = plan.notes.map((note) => t(`note.${note}`));

  return (
    <section aria-labelledby="plan-todo" className="border-t border-hairline pt-8">
      <h2 id="plan-todo" className="text-display-sm text-ink">
        {t("memberPlan.whatToDo")}
      </h2>
      <div className="mt-4 grid grid-cols-1 gap-4 tablet:grid-cols-2">
        <Card
          id="plan-going-out"
          icon={Footprints}
          title={t("memberPlan.cardGoingOut")}
          {...why("going_out", best ? t("memberPlan.whyGoingOutRule", { name }) : null)}
        >
          <Lines items={goingOut} />
        </Card>
        <Card
          id="plan-mask"
          icon={Shield}
          title={t("memberPlan.cardMask")}
          {...why("mask", plan.mask === "none_needed" ? null : t("memberPlan.whyMaskRule"))}
        >
          <Lines items={mask} />
        </Card>
        {home.length ? (
          <Card
            id="plan-home"
            icon={House}
            title={t("memberPlan.atHome")}
            {...why("home", t("memberPlan.whyHomeRule"))}
          >
            <Lines items={home} />
          </Card>
        ) : null}
        {travel.length || plan.low_emission_tip ? (
          <Card
            id="plan-travel"
            icon={Bus}
            title={t("memberPlan.gettingAround")}
            {...why("travel", plan.low_emission_tip ? t("memberPlan.whyTravelRule") : null)}
          >
            {travel.length ? <Lines items={travel} /> : null}
            {plan.low_emission_tip ? (
              <>
                <p>
                  {t("memberPlan.lowEmission", { option: t(`option.${plan.low_emission_tip}`) })}
                </p>
                <ButtonLink to="/impact" variant="secondary" size="sm" className="mt-2 self-start">
                  {t("memberPlan.seeImpact")}
                </ButtonLink>
              </>
            ) : null}
          </Card>
        ) : null}
      </div>
    </section>
  );
}
