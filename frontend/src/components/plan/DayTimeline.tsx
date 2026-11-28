import { CalendarPlus } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import type { MemberPlan, PlanStory, RiskLevel } from "../../lib/api";
import { formatHour } from "../../lib/format";
import { ButtonLink } from "../ui/Button";
import { AiText } from "./AiText";
import { routineActionText } from "./planText";
import { RISK_SHADE, RiskBadge } from "./RiskBadge";

const HOUR_MS = 3_600_000;
const LEVELS: RiskLevel[] = ["low", "moderate", "high", "very_high"];

interface Props {
  plan: MemberPlan;
  timeZone: string;
  story: PlanStory | null;
  /** For the "now" line; a prop so tests can fix it. */
  now?: Date;
}

/**
 * The person's day: a strip of hourly risk with their usual activities and the best window
 * marked (a picture; the same information is in the list below and the hourly table), then each
 * activity with what to do about it.
 */
export function DayTimeline({ plan, timeZone, story, now = new Date() }: Props) {
  const { t } = useTranslation();
  const detailsId = useId();
  const name = plan.nickname;
  const hours = plan.hourly;
  const first = hours[0] ? Date.parse(hours[0].time) : 0;
  const count = hours.length;
  const column = (iso: string) => Math.floor((Date.parse(iso) - first) / HOUR_MS);
  const span = (startIso: string, endIso: string) => {
    const start = Math.max(0, column(startIso));
    const end = Math.min(count, Math.ceil((Date.parse(endIso) - first) / HOUR_MS));
    return end > start ? { start, end } : null;
  };
  const columns = { gridTemplateColumns: `repeat(${count}, minmax(0, 1fr))` };
  const best = plan.best_window ? span(plan.best_window.start, plan.best_window.end) : null;
  const nowColumn = (now.getTime() - first) / HOUR_MS;
  const showNow = count > 0 && nowColumn >= 0 && nowColumn <= count;
  // About six time labels, each with room to its right (fits a 320 px screen, no scrolling).
  const labelEvery = Math.max(2, Math.ceil(count / 6));
  const routine = plan.routine ?? [];
  const placed = routine.map((item) => span(item.start, item.end));
  const editLink = `/family?edit=${encodeURIComponent(plan.member_id)}`;

  return (
    <section aria-labelledby="plan-day" className="border-t border-hairline pt-8">
      <h2 id="plan-day" className="text-display-sm text-ink">
        {t("memberPlan.dayTitle")}
      </h2>

      {count > 0 ? (
        <div className="mt-4 rounded-md border border-hairline p-4">
          <div
            role="img"
            aria-label={t("memberPlan.timelineLabel", { name })}
            aria-describedby={detailsId}
          >
            <div className="grid h-3 items-end" style={columns}>
              {best ? (
                <div
                  className="h-3 rounded-t-sm border-x-2 border-t-2 border-ink"
                  style={{ gridColumn: `${best.start + 1} / ${best.end + 1}` }}
                />
              ) : null}
            </div>
            {/* The "now" line belongs to the strip only, so it never runs into the labels. */}
            <div className="relative">
              <div
                className="grid h-8 overflow-hidden rounded-sm border border-hairline"
                style={columns}
              >
                {hours.map((h) => (
                  <div
                    key={h.time}
                    className={`border-r border-canvas last:border-r-0 ${
                      h.risk ? RISK_SHADE[h.risk] : "bg-surface-soft"
                    }`}
                  />
                ))}
              </div>
              {showNow ? (
                <div
                  className="pointer-events-none absolute -top-1 -bottom-1 w-1 -translate-x-1/2 rounded-full bg-ink ring-2 ring-canvas"
                  style={{ left: `${(nowColumn / count) * 100}%` }}
                />
              ) : null}
            </div>
            {placed.some(Boolean) ? (
              <div className="mt-1 grid gap-y-1" style={columns}>
                {placed.map((slot, i) =>
                  slot ? (
                    <div
                      key={i}
                      className="flex h-5 items-center justify-center rounded-xs border border-muted-soft bg-surface-strong text-caption-sm text-ink"
                      style={{ gridColumn: `${slot.start + 1} / ${slot.end + 1}`, gridRow: i + 1 }}
                    >
                      {i + 1}
                    </div>
                  ) : null,
                )}
              </div>
            ) : null}
            <div className="mt-1 grid text-caption-sm text-muted" style={columns}>
              {hours.map((h, i) => (
                <span key={h.time} className="whitespace-nowrap">
                  {i % labelEvery === 0 && i + labelEvery <= count
                    ? formatHour(h.time, timeZone)
                    : ""}
                </span>
              ))}
            </div>
          </div>
          <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-caption-sm text-muted">
            {LEVELS.map((level) => (
              <li key={level} className="inline-flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className={`inline-block h-3 w-4 rounded-xs border border-ink ${RISK_SHADE[level]}`}
                />
                {t(`risk.${level}`)}
              </li>
            ))}
            {best ? (
              <li className="inline-flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="inline-block h-2 w-4 rounded-t-xs border-x-2 border-t-2 border-ink"
                />
                {t("memberPlan.timelineBest")}
              </li>
            ) : null}
            {showNow ? (
              <li className="inline-flex items-center gap-1.5">
                <span aria-hidden="true" className="inline-block h-3 w-1 rounded-full bg-ink" />
                {t("memberPlan.timelineNow")}
              </li>
            ) : null}
          </ul>
          <p id={detailsId} className="mt-2 text-caption-sm text-muted">
            {t("memberPlan.timelineDetails")}
          </p>
        </div>
      ) : null}

      {routine.length ? (
        <ol className="mt-6 flex flex-col divide-y divide-hairline-soft">
          {routine.map((item, i) => (
            <li key={`${i}-${item.kind}-${item.start}`} className="flex gap-4 py-4 first:pt-0">
              <span
                aria-hidden="true"
                className="flex size-7 shrink-0 items-center justify-center rounded-full border border-muted-soft bg-surface-strong text-caption text-ink"
              >
                {i + 1}
              </span>
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-title-md text-ink">{t(`routine.kind.${item.kind}`)}</h3>
                  <RiskBadge risk={item.risk} />
                </div>
                <p className="text-body-sm text-muted">
                  {t("memberPlan.routineUsual", {
                    start: formatHour(item.start, timeZone),
                    end: formatHour(item.end, timeZone),
                  })}
                </p>
                <p className="text-body-md text-ink">{routineActionText(item, timeZone, t)}</p>
                {story?.routine?.[i] ? (
                  <AiText text={story.routine[i] ?? ""} className="text-body-sm text-body" />
                ) : null}
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <div className="mt-6 flex flex-col gap-4 rounded-md bg-surface-soft p-6 tablet:flex-row tablet:items-center tablet:justify-between">
          <p className="max-w-[60ch] text-body-md text-body">{t("memberPlan.dayEmpty")}</p>
          <ButtonLink
            to={editLink}
            variant="secondary"
            size="sm"
            className="shrink-0"
            icon={<CalendarPlus aria-hidden="true" className="size-4" strokeWidth={1.75} />}
          >
            {t("memberPlan.dayEmptyCta")}
          </ButtonLink>
        </div>
      )}
    </section>
  );
}
