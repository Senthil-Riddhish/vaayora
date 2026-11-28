/**
 * Recharts lives only in this file, which is lazy-loaded, so the chart library never
 * weighs on the first page load. Values come straight from the API's forecast hours.
 */
import { useTranslation } from "react-i18next";
import {
  Bar,
  BarChart,
  Cell,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { HourlyAqi, TimeWindow } from "../../lib/api";
import { formatDayHour, formatNumber } from "../../lib/format";
import { AQI_STYLE } from "./aqiStyle";

interface ForecastChartProps {
  hours: HourlyAqi[];
  timeZone: string;
  bestWindow: TimeWindow | null | undefined;
  /** Accessible name; defaults to the forecast chart's. */
  label?: string;
}

export default function ForecastChart({ hours, timeZone, bestWindow, label }: ForecastChartProps) {
  const { t } = useTranslation();
  const data = hours.map((h) => ({
    time: h.time,
    aqi: h.aqi ?? 0,
    category: h.category,
  }));
  // Every 6 h as candidates; Recharts drops labels that would collide (narrow screens, Hindi).
  const ticks = data.filter((_, i) => i % 6 === 0).map((d) => d.time);
  // The AQI scale ends at 500: round the axis top up to the next 100, never past 500.
  const top = Math.min(
    500,
    Math.max(100, Math.ceil(Math.max(...data.map((d) => d.aqi)) / 100) * 100),
  );

  return (
    <figure aria-label={label ?? t("forecast.chartLabel")} className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          margin={{ top: 8, right: 8, bottom: 0, left: -16 }}
          // The table view is the accessible alternative; avoid an unlabeled tab stop.
          accessibilityLayer={false}
        >
          <XAxis
            dataKey="time"
            ticks={ticks}
            interval="preserveStartEnd"
            minTickGap={16}
            tickFormatter={(value: string) => formatDayHour(value, timeZone)}
            tick={{ fontSize: 12, fill: "var(--color-muted)" }}
            tickLine={false}
            axisLine={{ stroke: "var(--color-hairline)" }}
          />
          <YAxis
            domain={[0, top]}
            ticks={Array.from({ length: top / 100 + 1 }, (_, i) => i * 100)}
            tick={{ fontSize: 12, fill: "var(--color-muted)" }}
            tickLine={false}
            axisLine={false}
            allowDecimals={false}
          />
          {bestWindow ? (
            <ReferenceArea
              x1={bestWindow.start}
              x2={hours.find((h) => h.time >= bestWindow.end)?.time ?? bestWindow.end}
              fill="var(--color-ink)"
              fillOpacity={0.08}
            />
          ) : null}
          <Tooltip
            cursor={{ fill: "var(--color-surface-strong)" }}
            labelFormatter={(value) => formatDayHour(String(value), timeZone)}
            formatter={(value, _name, item) => {
              const category = (item.payload as { category: HourlyAqi["category"] }).category;
              const label = category ? t(`aqi.category.${category}`) : "";
              return [`${formatNumber(Number(value))} · ${label}`, t("forecast.tooltip")];
            }}
          />
          <Bar dataKey="aqi" radius={[2, 2, 0, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell
                key={d.time}
                fill={d.category ? AQI_STYLE[d.category].color : "var(--color-hairline)"}
                // Thin ink edge keeps light CPCB colours (yellow, light green) visible on white
                // (WCAG 1.4.11 non-text contrast) without changing the official fills.
                stroke="var(--color-ink)"
                strokeOpacity={0.45}
                strokeWidth={1}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}
