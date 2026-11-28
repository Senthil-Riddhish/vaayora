/**
 * Recharts lives only in lazy-loaded files, so the chart library never weighs on the first
 * page load. Bar height is the risk level (1-4) computed by the backend; colour is a
 * supporting cue only (the tooltip, table view and summary carry the words).
 */
import { useTranslation } from "react-i18next";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { HourlyRisk, RiskLevel } from "../../lib/api";
import { formatHour, formatNumber } from "../../lib/format";

const LEVELS: RiskLevel[] = ["low", "moderate", "high", "very_high"];
// Neutral ink shades: darker = higher risk (≥ 3:1 against white from "moderate" up).
const SHADE: Record<RiskLevel, string> = {
  low: "var(--color-border-strong)",
  moderate: "var(--color-muted-soft)",
  high: "var(--color-muted)",
  very_high: "var(--color-ink)",
};

interface Props {
  hours: HourlyRisk[];
  timeZone: string;
  label: string;
}

export default function RiskChart({ hours, timeZone, label }: Props) {
  const { t } = useTranslation();
  const data = hours.map((h) => ({
    time: h.time,
    level: h.risk ? LEVELS.indexOf(h.risk) + 1 : 0,
    risk: h.risk,
    aqi: h.aqi,
  }));
  const ticks = data.filter((_, i) => i % 3 === 0).map((d) => d.time);

  return (
    <figure aria-label={label} className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          margin={{ top: 8, right: 8, bottom: 0, left: 8 }}
          // The table view is the accessible alternative; avoid an unlabeled tab stop.
          accessibilityLayer={false}
        >
          <XAxis
            dataKey="time"
            ticks={ticks}
            interval="preserveStartEnd"
            minTickGap={16}
            tickFormatter={(value: string) => formatHour(value, timeZone)}
            tick={{ fontSize: 12, fill: "var(--color-muted)" }}
            tickLine={false}
            axisLine={{ stroke: "var(--color-hairline)" }}
          />
          {/* Bar height = level; the legend under the chart names the levels. */}
          <YAxis domain={[0, 4]} hide />
          <Tooltip
            cursor={{ fill: "var(--color-surface-strong)" }}
            labelFormatter={(value) => formatHour(String(value), timeZone)}
            formatter={(_value, _name, item) => {
              const payload = item.payload as { risk: RiskLevel | null; aqi: number | null };
              const risk = payload.risk ? t(`risk.${payload.risk}`) : t("risk.unknown");
              const aqi =
                payload.aqi != null
                  ? ` · ${t("memberPlan.colAqi")} ${formatNumber(payload.aqi)}`
                  : "";
              return [`${risk}${aqi}`, t("memberPlan.colRisk")];
            }}
          />
          <Bar dataKey="level" radius={[2, 2, 0, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell
                key={d.time}
                fill={d.risk ? SHADE[d.risk] : "var(--color-hairline)"}
                // Solid ink edge keeps every bar ≥ 3:1 against white (WCAG 1.4.11).
                stroke="var(--color-ink)"
                strokeOpacity={1}
                strokeWidth={1}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}
