import { House } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { Me, PlanDay } from "../../lib/api";
import { formatHour } from "../../lib/format";
import { usePlans } from "../../lib/plans";
import { ButtonLink } from "../ui/Button";
import { ErrorState } from "../ui/ErrorState";
import { Disclaimer } from "./Disclaimer";
import { MemberPlanCard } from "./MemberPlanCard";

/**
 * Signed-in Dashboard: one short plan per family member for the home area. Hidden until the
 * family exists (the setup card covers that); asks for a home area when none is saved.
 */
export function FamilyToday({ me, day }: { me: Me; day: PlanDay }) {
  const { t } = useTranslation();
  const ready = me.home !== null && me.member_count > 0;
  const plans = usePlans(day, ready);
  const title = t(day === "today" ? "plans.titleToday" : "plans.titleTomorrow");

  if (me.member_count === 0) return null;

  return (
    <section aria-labelledby="family-plans-title">
      <h2 id="family-plans-title" className="text-display-sm text-ink">
        {title}
      </h2>
      {me.home === null ? (
        <div className="mt-4 flex flex-col gap-4 rounded-md border border-hairline p-6 tablet:flex-row tablet:items-center tablet:justify-between">
          <p className="flex items-start gap-3 text-body-md text-body">
            <House
              aria-hidden="true"
              className="mt-0.5 size-5 shrink-0 text-ink"
              strokeWidth={1.75}
            />
            {t("plans.homeRequired")}
          </p>
          <ButtonLink to="/settings" variant="secondary" size="sm" className="shrink-0">
            {t("plans.homeRequiredCta")}
          </ButtonLink>
        </div>
      ) : plans.isPending ? (
        <div
          aria-hidden="true"
          className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-4 tablet:grid-cols-2 desktop:grid-cols-3"
        >
          {Array.from({ length: Math.min(me.member_count, 3) }, (_, i) => (
            <div key={i} className="h-72 rounded-md bg-surface-soft motion-safe:animate-pulse" />
          ))}
        </div>
      ) : plans.isError ? (
        <div className="mt-4">
          <ErrorState error={plans.error} onRetry={() => void plans.refetch()} />
        </div>
      ) : (
        <>
          <ul className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-4 tablet:grid-cols-2 desktop:grid-cols-3">
            {plans.data.members.map((plan) => (
              <li key={plan.member_id}>
                <MemberPlanCard plan={plan} timeZone={plans.data.timezone} />
              </li>
            ))}
          </ul>
          <p className="mt-3 flex flex-wrap items-center gap-2 text-caption-sm text-muted">
            <span>
              {t("plans.source", {
                source: t(`plans.sourceName.${plans.data.source}`),
                clock: formatHour(plans.data.fetched_at, plans.data.timezone),
              })}
            </span>
            {plans.data.is_stale ? (
              <span className="rounded-xs border border-ink px-2 py-0.5 text-ink">
                {t("aqi.stale")}
              </span>
            ) : null}
          </p>
          <Disclaimer className="mt-2" />
        </>
      )}
    </section>
  );
}
