import { Layers, Thermometer, Wind, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { AqiReading } from "../../lib/api";
import { formatNumber } from "../../lib/format";

/** Wind, temperature and mixing height: the weather that traps or clears pollution. */
export function WeatherStrip({ weather }: { weather: AqiReading["weather"] }) {
  const { t } = useTranslation();
  const show = (
    value: number | null | undefined,
    key: "weather.celsius" | "weather.kmh" | "weather.metres",
  ) => (value == null ? t("weather.unknown") : t(key, { value: formatNumber(value) }));

  const items: { icon: LucideIcon; label: string; value: string; help?: string }[] = [
    {
      icon: Thermometer,
      label: t("weather.temperature"),
      value: show(weather?.temperature_c, "weather.celsius"),
    },
    { icon: Wind, label: t("weather.wind"), value: show(weather?.wind_kmh, "weather.kmh") },
    {
      icon: Layers,
      label: t("weather.mixing"),
      value: show(weather?.boundary_layer_m, "weather.metres"),
      help: t("weather.mixingHelp"),
    },
  ];

  return (
    <section aria-labelledby="weather-title">
      <h2 id="weather-title" className="text-display-sm text-ink">
        {t("weather.title")}
      </h2>
      <dl className="mt-4 grid gap-3 tablet:grid-cols-3">
        {items.map(({ icon: Icon, label, value, help }) => (
          <div key={label} className="rounded-md border border-hairline p-4">
            <dt className="flex items-center gap-2 text-body-sm text-muted">
              <Icon aria-hidden="true" className="size-5 shrink-0 text-ink" strokeWidth={1.75} />
              {label}
            </dt>
            <dd className="mt-1 text-title-md text-ink">{value}</dd>
            {help ? <dd className="mt-1 text-caption-sm text-muted">{help}</dd> : null}
          </div>
        ))}
      </dl>
    </section>
  );
}
