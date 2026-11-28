import { ChartColumn, Table2 } from "lucide-react";
import { Suspense, lazy, useState } from "react";
import { useTranslation } from "react-i18next";

import type { ChatChart } from "../../lib/api";
import { formatHour, formatNumber } from "../../lib/format";
import { SegmentedToggle } from "../ui/SegmentedToggle";

const RiskChart = lazy(() => import("../plan/RiskChart"));
const ForecastChart = lazy(() => import("../air/ForecastChart"));

/** A chart sent with an answer (built by the backend from data), with a table view. */
export function AnswerChart({ chart }: { chart: ChatChart }) {
  const { t } = useTranslation();
  const [view, setView] = useState<"chart" | "table">("chart");
  const tz = chart.timezone;
  const isRisk = chart.kind === "risk";

  return (
    <div className="mt-4 rounded-md border border-hairline p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-body-sm text-ink">{chart.title}</p>
        <SegmentedToggle
          label={t("chat.chartView")}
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
      <div className="mt-3">
        {view === "chart" ? (
          // Same height as the chart that loads, so nothing shifts.
          <Suspense
            fallback={
              <div className={`${isRisk ? "h-64" : "h-72"} w-full rounded-sm bg-surface-soft`} />
            }
          >
            {isRisk ? (
              <RiskChart
                hours={chart.points.map((p) => ({ ...p, risk: p.risk ?? null }))}
                timeZone={tz}
                label={chart.title}
              />
            ) : (
              <ForecastChart
                hours={chart.points.map((p) => ({ ...p, dominant_pollutant: null }))}
                timeZone={tz}
                bestWindow={null}
                label={chart.title}
              />
            )}
          </Suspense>
        ) : (
          <div
            className="max-h-72 overflow-y-auto"
            // A scrollable region must be keyboard-focusable (axe: scrollable-region-focusable).
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
            tabIndex={0}
            role="region"
            aria-label={chart.title}
          >
            <table className="w-full text-left text-body-sm">
              <caption className="sr-only">{chart.title}</caption>
              <thead className="sticky top-0 bg-canvas">
                <tr className="border-b border-hairline text-muted">
                  <th scope="col" className="py-2 pr-4 font-normal">
                    {t("memberPlan.colTime")}
                  </th>
                  <th scope="col" className="py-2 pr-4 font-normal">
                    {t("memberPlan.colAqi")}
                  </th>
                  <th scope="col" className="py-2 font-normal">
                    {isRisk ? t("memberPlan.colRisk") : t("forecast.colCategory")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {chart.points.map((point) => (
                  <tr key={point.time} className="border-b border-hairline-soft">
                    <th scope="row" className="py-2 pr-4 font-normal text-ink">
                      {formatHour(point.time, tz)}
                    </th>
                    <td className="py-2 pr-4 text-ink">
                      {point.aqi != null ? formatNumber(point.aqi) : t("forecast.noData")}
                    </td>
                    <td className="py-2 text-ink">
                      {isRisk
                        ? point.risk
                          ? t(`risk.${point.risk}`)
                          : t("risk.unknown")
                        : point.category
                          ? t(`aqi.category.${point.category}`)
                          : t("forecast.noData")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
