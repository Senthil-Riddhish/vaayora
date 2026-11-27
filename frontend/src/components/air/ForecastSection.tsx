import { ChartColumn, Table2 } from "lucide-react";
import { Suspense, lazy, useState } from "react";
import { useTranslation } from "react-i18next";

import type { Forecast } from "../../lib/api";
import { formatDayHour, formatHour, formatNumber } from "../../lib/format";
import { CategoryBadge } from "./CategoryBadge";

const ForecastChart = lazy(() => import("./ForecastChart"));

type View = "chart" | "table";

/** 72-hour forecast: chart or table (same data), plus a one-sentence summary. */
export function ForecastSection({
  forecast,
  day,
}: {
  forecast: Forecast;
  day: "today" | "tomorrow";
}) {
  const { t } = useTranslation();
  const [view, setView] = useState<View>("chart");
  const outlook = forecast.days[day === "today" ? 0 : 1];
  const tz = forecast.timezone;
  const best = outlook?.best_window;

  const summary =
    outlook?.max_aqi != null && outlook.max_category
      ? best
        ? t("forecast.summary", {
            day: t(`forecast.${day}`),
            peak: formatNumber(outlook.max_aqi),
            peakCategory: t(`aqi.category.${outlook.max_category}`),
            start: formatHour(best.start, tz),
            end: formatHour(best.end, tz),
            best: formatNumber(best.mean_aqi),
          })
        : t("forecast.summaryNoWindow", {
            day: t(`forecast.${day}`),
            peak: formatNumber(outlook.max_aqi),
            peakCategory: t(`aqi.category.${outlook.max_category}`),
          })
      : null;

  return (
    <section aria-labelledby="forecast-title">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h2 id="forecast-title" className="text-display-sm text-ink">
          {t("forecast.title")}
        </h2>
        <div
          role="group"
          aria-label={t("forecast.viewLabel")}
          className="inline-flex rounded-full border border-hairline p-0.5"
        >
          {(
            [
              ["chart", ChartColumn, t("forecast.chart")],
              ["table", Table2, t("forecast.table")],
            ] as const
          ).map(([value, Icon, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={view === value}
              onClick={() => setView(value)}
              className={[
                "inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-button-sm transition-colors duration-150",
                view === value ? "bg-ink text-canvas" : "text-muted hover:text-ink",
              ].join(" ")}
            >
              <Icon aria-hidden="true" className="size-4" strokeWidth={1.75} />
              {label}
            </button>
          ))}
        </div>
      </div>

      {summary ? <p className="mt-3 max-w-[70ch] text-body-md text-body">{summary}</p> : null}

      <div className="mt-6 rounded-md border border-hairline p-4 tablet:p-6">
        {view === "chart" ? (
          <Suspense fallback={<div className="h-72 w-full rounded-sm bg-surface-soft" />}>
            <ForecastChart hours={forecast.hours} timeZone={tz} bestWindow={best} />
          </Suspense>
        ) : (
          <div
            className="max-h-96 overflow-y-auto"
            // A scrollable region must be keyboard-focusable (axe: scrollable-region-focusable).
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
            tabIndex={0}
            role="region"
            aria-label={t("forecast.tableCaption")}
          >
            <table className="w-full text-left text-body-sm">
              <caption className="sr-only">{t("forecast.tableCaption")}</caption>
              <thead className="sticky top-0 bg-canvas">
                <tr className="border-b border-hairline text-muted">
                  <th scope="col" className="py-2 pr-4 font-normal">
                    {t("forecast.colTime")}
                  </th>
                  <th scope="col" className="py-2 pr-4 font-normal">
                    {t("forecast.colAqi")}
                  </th>
                  <th scope="col" className="py-2 font-normal">
                    {t("forecast.colCategory")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {forecast.hours.map((hour) => (
                  <tr key={hour.time} className="border-b border-hairline-soft">
                    <th scope="row" className="py-2 pr-4 font-normal text-ink">
                      {formatDayHour(hour.time, tz)}
                    </th>
                    <td className="py-2 pr-4 text-ink">
                      {hour.aqi != null ? formatNumber(hour.aqi) : t("forecast.noData")}
                    </td>
                    <td className="py-2">
                      {hour.category ? (
                        <CategoryBadge category={hour.category} />
                      ) : (
                        t("forecast.noData")
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {view === "chart" && best ? (
        <p className="mt-3 flex items-center gap-2 text-caption-sm text-muted">
          <span aria-hidden="true" className="inline-block h-3 w-5 rounded-xs bg-ink/10" />
          {t("forecast.bestWindowLegend")}
        </p>
      ) : null}
      <p className="mt-2 flex flex-wrap items-center gap-2 text-caption-sm text-muted">
        <span>{t("forecast.source", { clock: formatHour(forecast.fetched_at, tz) })}</span>
        {forecast.is_stale ? (
          <span className="rounded-xs border border-ink px-2 py-0.5 text-ink">
            {t("aqi.stale")}
          </span>
        ) : null}
      </p>
      <p className="mt-1 text-caption-sm text-muted">{t("forecast.hourlyNote")}</p>
    </section>
  );
}
