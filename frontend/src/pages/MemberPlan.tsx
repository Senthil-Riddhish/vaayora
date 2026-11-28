import { ArrowLeft, ChartColumn, Table2 } from "lucide-react";
import { Suspense, lazy, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";

import { SignedInOnly } from "../components/layout/SignedInOnly";
import { Disclaimer } from "../components/plan/Disclaimer";
import { RISK_SHADE, RiskBadge } from "../components/plan/RiskBadge";
import { ButtonLink } from "../components/ui/Button";
import { ErrorState } from "../components/ui/ErrorState";
import { SegmentedToggle } from "../components/ui/SegmentedToggle";
import {
  ApiError,
  type MemberPlan as Plan,
  type MemberPlanResponse,
  type PlanDay,
  type RiskLevel,
} from "../lib/api";
import { formatHour, formatNumber } from "../lib/format";
import { useMemberPlan } from "../lib/plans";
import { useDocumentTitle } from "../lib/useDocumentTitle";

const RiskChart = lazy(() => import("../components/plan/RiskChart"));

const LEVELS: RiskLevel[] = ["low", "moderate", "high", "very_high"];

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t border-hairline pt-8">
      <h2 id={id} className="text-display-sm text-ink">
        {title}
      </h2>
      {children}
    </section>
  );
}

function BulletList({ items }: { items: string[] }) {
  return (
    <ul className="mt-4 flex max-w-[70ch] list-disc flex-col gap-2 pl-5 text-body-md text-body">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

function Advice({ plan, tz }: { plan: Plan; tz: string }) {
  const { t } = useTranslation();
  const time = (iso: string) => formatHour(iso, tz);
  const best = plan.best_window;
  const peak = plan.peak_window;

  const items: string[] = [];
  if (plan.outdoor) {
    items.push(
      plan.outdoor_scope === "best_window"
        ? t(`outdoorWindow.${plan.outdoor}`)
        : t(`outdoor.${plan.outdoor}`),
    );
  }
  items.push(
    best
      ? t("plans.bestTime", { start: time(best.start), end: time(best.end) })
      : plan.no_window_reason === "past"
        ? t("plans.noWindowPast")
        : t("plans.noWindowData"),
  );
  items.push(t(`maskAdvice.${plan.mask}`));
  if (plan.mask_caution) items.push(t("maskAdvice.caution"));
  if (plan.mask_upgrade) items.push(t("maskAdvice.upgrade"));
  for (const note of plan.notes) items.push(t(`note.${note}`));
  if (peak)
    items.push(t("memberPlan.peakWindow", { start: time(peak.start), end: time(peak.end) }));

  const indoor = plan.indoor.flatMap((tip) => {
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

  const exposure = plan.exposure;
  return (
    <>
      <Section id="plan-todo" title={t("memberPlan.whatToDo")}>
        <BulletList items={items} />
      </Section>
      {indoor.length ? (
        <Section id="plan-home" title={t("memberPlan.atHome")}>
          <BulletList items={indoor} />
        </Section>
      ) : null}
      {plan.low_emission_tip ? (
        <Section id="plan-travel" title={t("memberPlan.gettingAround")}>
          <p className="mt-4 text-body-md text-body">
            {t("memberPlan.lowEmission", { option: t(`option.${plan.low_emission_tip}`) })}
          </p>
          <ButtonLink to="/impact" variant="secondary" size="sm" className="mt-4">
            {t("memberPlan.seeImpact")}
          </ButtonLink>
        </Section>
      ) : null}
      <Section id="plan-exposure" title={t("memberPlan.exposureTitle")}>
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
        {exposure ? (
          <p className="mt-2 text-caption-sm text-muted">{t("memberPlan.exposureNote")}</p>
        ) : null}
      </Section>
    </>
  );
}

function Hourly({ data, day }: { data: MemberPlanResponse; day: PlanDay }) {
  const { t } = useTranslation();
  const [view, setView] = useState<"chart" | "table">("chart");
  const { plan, timezone: tz } = data;
  const name = plan.nickname;
  const time = (iso: string) => formatHour(iso, tz);
  const summary = [
    t("memberPlan.hourlySummary", {
      when: t(`forecast.${day}`),
      risk: plan.max_risk ? t(`risk.${plan.max_risk}`) : t("risk.unknown"),
    }),
    plan.peak_window
      ? t("memberPlan.summaryPeak", {
          start: time(plan.peak_window.start),
          end: time(plan.peak_window.end),
        })
      : null,
    plan.best_window
      ? t("memberPlan.summaryBest", {
          start: time(plan.best_window.start),
          end: time(plan.best_window.end),
        })
      : null,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <Section id="plan-hourly" title={t("memberPlan.hourlyTitle")}>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-[70ch] text-body-md text-body">{summary}</p>
        <SegmentedToggle
          label={t("memberPlan.viewLabel")}
          value={view}
          onChange={setView}
          options={[
            {
              value: "chart",
              label: t("forecast.chart"),
              icon: <ChartColumn aria-hidden="true" className="size-4" strokeWidth={1.75} />,
            },
            {
              value: "table",
              label: t("forecast.table"),
              icon: <Table2 aria-hidden="true" className="size-4" strokeWidth={1.75} />,
            },
          ]}
        />
      </div>
      <div className="mt-4 rounded-md border border-hairline p-4 tablet:p-6">
        {view === "chart" ? (
          <>
            <Suspense fallback={<div className="h-64 w-full rounded-sm bg-surface-soft" />}>
              <RiskChart
                hours={plan.hourly}
                timeZone={tz}
                label={t("memberPlan.chartLabel", { name })}
              />
            </Suspense>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-caption-sm text-muted">
              <span>{t("memberPlan.legend")}</span>
              {LEVELS.map((level) => (
                <span key={level} className="inline-flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className={`inline-block h-3 w-4 rounded-xs border border-ink ${RISK_SHADE[level]}`}
                  />
                  {t(`risk.${level}`)}
                </span>
              ))}
            </div>
          </>
        ) : (
          <div
            className="max-h-96 overflow-y-auto"
            // A scrollable region must be keyboard-focusable (axe: scrollable-region-focusable).
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
            tabIndex={0}
            role="region"
            aria-label={t("memberPlan.tableCaption", { name })}
          >
            <table className="w-full text-left text-body-sm">
              <caption className="sr-only">{t("memberPlan.tableCaption", { name })}</caption>
              <thead className="sticky top-0 bg-canvas">
                <tr className="border-b border-hairline text-muted">
                  <th scope="col" className="py-2 pr-4 font-normal">
                    {t("memberPlan.colTime")}
                  </th>
                  <th scope="col" className="py-2 pr-4 font-normal">
                    {t("memberPlan.colAqi")}
                  </th>
                  <th scope="col" className="py-2 font-normal">
                    {t("memberPlan.colRisk")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {plan.hourly.map((hour) => (
                  <tr key={hour.time} className="border-b border-hairline-soft">
                    <th scope="row" className="py-2 pr-4 font-normal text-ink">
                      {time(hour.time)}
                    </th>
                    <td className="py-2 pr-4 text-ink">
                      {hour.aqi != null ? formatNumber(hour.aqi) : t("forecast.noData")}
                    </td>
                    <td className="py-2 text-ink">
                      {hour.risk ? t(`risk.${hour.risk}`) : t("risk.unknown")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <p className="mt-2 flex flex-wrap items-center gap-2 text-caption-sm text-muted">
        <span>
          {t("plans.source", {
            source: t(`plans.sourceName.${data.source}`),
            clock: formatHour(data.fetched_at, tz),
          })}
        </span>
        {data.is_stale ? (
          <span className="rounded-xs border border-ink px-2 py-0.5 text-ink">
            {t("aqi.stale")}
          </span>
        ) : null}
      </p>
    </Section>
  );
}

function PlanContent({ memberId, day }: { memberId: string; day: PlanDay }) {
  const { t } = useTranslation();
  const query = useMemberPlan(memberId, day);

  if (query.isPending) {
    return (
      <div aria-hidden="true" className="flex flex-col gap-6">
        <div className="h-48 rounded-md bg-surface-soft motion-safe:animate-pulse" />
        <div className="h-72 rounded-md bg-surface-soft motion-safe:animate-pulse" />
      </div>
    );
  }
  if (query.isError) {
    return query.error instanceof ApiError && query.error.code === "member_not_found" ? (
      <p role="alert" className="text-body-md text-body">
        {t("memberPlan.notFound")}
      </p>
    ) : (
      <ErrorState error={query.error} onRetry={() => void query.refetch()} />
    );
  }
  return (
    // While another day loads, the previous plan stays (no layout jump) and is marked busy.
    <div className="flex flex-col gap-8" aria-busy={query.isPlaceholderData || undefined}>
      <div>
        <RiskBadge risk={query.data.plan.max_risk} />
      </div>
      <Advice plan={query.data.plan} tz={query.data.timezone} />
      <Hourly data={query.data} day={day} />
      <Disclaimer />
    </div>
  );
}

/** One family member's full plan: advice, exposure avoided, hourly risk (chart + table). */
export default function MemberPlan() {
  const { t } = useTranslation();
  const { memberId = "" } = useParams();
  const [day, setDay] = useState<PlanDay>("today");
  // The h1 and tab title render for everyone (guests see the sign-in prompt underneath);
  // the name appears once the plan has loaded.
  const plan = useMemberPlan(memberId, day);
  const name = plan.data?.plan.nickname;
  const title = name ? t("memberPlan.title", { name }) : t("memberPlan.pageTitle");
  useDocumentTitle(title);

  return (
    <div className="mx-auto w-full max-w-content px-4 py-10 tablet:px-6 desktop:px-10">
      <header className="mb-6">
        <h1 className="text-display-xl text-ink">{title}</h1>
      </header>
      <Link
        to="/family"
        className="mb-6 inline-flex min-h-11 items-center gap-2 text-body-sm text-ink underline-offset-4 hover:underline"
      >
        <ArrowLeft aria-hidden="true" className="size-4" strokeWidth={1.75} />
        {t("memberPlan.back")}
      </Link>
      <SignedInOnly message={t("signInPrompt.family")}>
        <div className="mb-8">
          <SegmentedToggle
            label={t("memberPlan.dayLabel")}
            value={day}
            onChange={setDay}
            options={[
              { value: "today", label: t("location.today") },
              { value: "tomorrow", label: t("location.tomorrow") },
            ]}
          />
        </div>
        <PlanContent memberId={memberId} day={day} />
      </SignedInOnly>
    </div>
  );
}
