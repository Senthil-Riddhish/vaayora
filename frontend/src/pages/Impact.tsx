import { Check, CircleAlert, Leaf } from "lucide-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { PurifierCalculator } from "../components/impact/PurifierCalculator";
import { SignedInOnly } from "../components/layout/SignedInOnly";
import { Button, ButtonLink } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";
import { PageContainer } from "../components/ui/PageContainer";
import { ApiError, type ImpactOptionCode, type MemberImpact } from "../lib/api";
import { formatNumber } from "../lib/format";
import { useImpactOptions, useImpactSummary, useRecordAction } from "../lib/plans";
import { useDocumentTitle } from "../lib/useDocumentTitle";

function MonthSummary() {
  const { t } = useTranslation();
  const summary = useImpactSummary();
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="rounded-md bg-surface-soft p-6 tablet:p-8">
      <h2 id={titleId} className="text-display-sm text-ink">
        {t("impact.summaryTitle")}
      </h2>
      {summary.isPending ? (
        <div
          aria-hidden="true"
          className="mt-4 h-12 rounded-sm bg-surface-strong motion-safe:animate-pulse"
        />
      ) : summary.isError ? (
        <div className="mt-4">
          <ErrorState error={summary.error} onRetry={() => void summary.refetch()} />
        </div>
      ) : summary.data.actions === 0 ? (
        <p className="mt-2 text-body-md text-body">{t("impact.summaryEmpty")}</p>
      ) : (
        <>
          <p className="mt-2 text-title-md text-ink">
            {t("impact.summary", {
              count: summary.data.actions,
              kg: formatNumber(summary.data.co2_kg, 1),
            })}
          </p>
          <p className="mt-1 text-body-sm text-muted">
            {t("impact.summaryTrees", { days: formatNumber(summary.data.tree_days) })}
          </p>
        </>
      )}
    </section>
  );
}

function MemberOptions({ member, days }: { member: MemberImpact; days: number }) {
  const { t } = useTranslation();
  const nameId = useId();
  const record = useRecordAction();
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);
  const done = new Set(member.done_today);

  const mark = (option: ImpactOptionCode, kg: number) => {
    setMessage(null);
    record.mutate(
      { memberId: member.member_id, option },
      {
        onSuccess: () =>
          setMessage({ text: t("impact.saved", { kg: formatNumber(kg, 2) }), error: false }),
        onError: (error) =>
          setMessage({
            text: t(`errors.${error instanceof ApiError ? error.code : "generic"}`),
            error: true,
          }),
      },
    );
  };

  return (
    <article aria-labelledby={nameId} className="rounded-md border border-hairline p-6">
      <h3 id={nameId} className="break-words text-title-md text-ink">
        {member.nickname}
      </h3>
      <p className="text-body-sm text-muted">
        {member.commute_mode === "none" || member.distance_km === 0
          ? t("impact.noTravel")
          : t("impact.travels", {
              mode: t(`commute.${member.commute_mode}`),
              km: formatNumber(member.distance_km, 1),
            })}
      </p>
      {member.options.length === 0 ? (
        member.commute_mode !== "none" && member.distance_km > 0 ? (
          <p className="mt-4 text-body-md text-body">{t("impact.noOptions")}</p>
        ) : null
      ) : (
        <ul className="mt-4 flex flex-col divide-y divide-hairline-soft">
          {member.options.map((option) => {
            const label = t(`option.${option.option}`);
            const isDone = done.has(option.option);
            return (
              <li
                key={option.option}
                className="flex flex-col gap-3 py-4 tablet:flex-row tablet:items-center tablet:justify-between"
              >
                <div className="min-w-0">
                  <p className="text-body-md text-ink">{label}</p>
                  <p className="text-body-sm text-body">
                    {t("impact.perDay", { kg: formatNumber(option.co2_kg_day, 2) })}
                  </p>
                  <p className="text-caption-sm text-muted">
                    {t("impact.perMonth", {
                      kg: formatNumber(option.co2_kg_month, 1),
                      days: formatNumber(days),
                      trees: formatNumber(option.tree_days_month),
                    })}
                  </p>
                </div>
                {/* One button for both states, so keyboard focus stays here after saving. */}
                <Button
                  variant={isDone ? "tertiary" : "secondary"}
                  size="sm"
                  className="shrink-0"
                  aria-disabled={isDone || undefined}
                  icon={
                    isDone ? <Check aria-hidden="true" className="size-4" strokeWidth={2} /> : null
                  }
                  aria-label={
                    isDone
                      ? `${t("impact.doneToday")}: ${label}`
                      : t("impact.markDoneFor", { option: label, name: member.nickname })
                  }
                  loading={record.isPending && record.variables.option === option.option}
                  onClick={() => {
                    if (!isDone) mark(option.option, option.co2_kg_day);
                  }}
                >
                  {isDone ? t("impact.doneToday") : t("impact.markDone")}
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      <p
        role="status"
        className={`mt-2 flex items-start gap-2 text-body-sm ${
          message?.error ? "text-error" : "text-muted"
        }`}
      >
        {message?.error ? (
          <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" strokeWidth={1.75} />
        ) : null}
        {message?.text}
      </p>
    </article>
  );
}

function FamilyImpact() {
  const { t } = useTranslation();
  const options = useImpactOptions();
  const titleId = useId();

  if (options.isPending) {
    return (
      <div
        aria-hidden="true"
        className="h-64 rounded-md bg-surface-soft motion-safe:animate-pulse"
      />
    );
  }
  if (options.isError) {
    return <ErrorState error={options.error} onRetry={() => void options.refetch()} />;
  }
  if (options.data.members.length === 0) {
    return (
      <EmptyState
        icon={Leaf}
        title={t("impact.emptyTitle")}
        body={t("plans.noMembers")}
        action={<ButtonLink to="/family">{t("plans.addMembersCta")}</ButtonLink>}
      />
    );
  }
  return (
    <section aria-labelledby={titleId}>
      <h2 id={titleId} className="text-display-sm text-ink">
        {t("impact.optionsTitle")}
      </h2>
      <ul className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-4 desktop:grid-cols-2">
        {options.data.members.map((member) => (
          <li key={member.member_id}>
            <MemberOptions member={member} days={options.data.days_per_month} />
          </li>
        ))}
      </ul>
      <p className="mt-3 max-w-[70ch] text-caption-sm text-muted">{t("impact.factorsNote")}</p>
    </section>
  );
}

/** Low-emission choices per person, "mark as done" with monthly totals, purifier calculator. */
export default function Impact() {
  const { t } = useTranslation();
  useDocumentTitle(t("impact.pageTitle"));
  return (
    <PageContainer title={t("impact.title")} subtitle={t("impact.intro")}>
      <div className="flex flex-col gap-section">
        <SignedInOnly message={t("signInPrompt.impact")}>
          <div className="flex flex-col gap-8">
            <MonthSummary />
            <FamilyImpact />
          </div>
        </SignedInOnly>
        <PurifierCalculator />
      </div>
    </PageContainer>
  );
}
