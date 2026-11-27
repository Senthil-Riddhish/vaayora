import { Clock, Factory, Satellite } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { AqiReading, HourlyAqi } from "../../lib/api";
import { formatHour, formatNumber, formatRelative } from "../../lib/format";
import { CategoryBadge } from "./CategoryBadge";

const CATEGORY_ORDER = ["good", "satisfactory", "moderate", "poor", "very_poor", "severe"] as const;

interface Props {
  reading: AqiReading;
  place: string;
  /** This hour's estimate from the forecast (API data), to flag a big gap from the 24-h value. */
  hourNow?: HourlyAqi | undefined;
  timeZone: string;
}

/** The one focal point of the page: official Indian AQI now, with provenance. */
export function AqiHeroCard({ reading, place, hourNow, timeZone }: Props) {
  const { t } = useTranslation();
  const SourceIcon = reading.source === "openaq" ? Factory : Satellite;
  const why = reading.why_today ?? [];
  const hourIsMuchWorse =
    hourNow?.aqi != null &&
    hourNow.category != null &&
    CATEGORY_ORDER.indexOf(hourNow.category) - CATEGORY_ORDER.indexOf(reading.category) >= 2;

  return (
    <section
      aria-labelledby="aqi-now-title"
      className="flex h-full flex-col rounded-md border border-hairline p-6 shadow-float tablet:p-8"
    >
      <h2 id="aqi-now-title" className="text-title-md text-ink">
        {t("aqi.nowTitle")} · {place}
      </h2>

      <div className="mt-4 flex flex-wrap items-end gap-x-6 gap-y-3">
        <p className="flex items-baseline gap-2">
          <span className="text-rating-display text-ink">
            {reading.aqi >= 500 ? "500+" : formatNumber(reading.aqi)}
          </span>
          <span className="text-body-sm text-muted">{t("aqi.label")}</span>
        </p>
        <div className="pb-2">
          <CategoryBadge category={reading.category} size="lg" />
        </div>
      </div>

      <p className="mt-3 text-body-md text-body">
        {t("aqi.mainPollutant", { name: t(`pollutants.${reading.dominant_pollutant}`) })}
        <span className="text-muted"> · {t("aqi.method")}</span>
      </p>
      {hourIsMuchWorse && hourNow?.aqi != null && hourNow.category ? (
        <p className="mt-2 max-w-[60ch] text-body-md text-ink">
          {t("aqi.hourNow", {
            aqi: formatNumber(hourNow.aqi),
            category: t(`aqi.category.${hourNow.category}`),
          })}
        </p>
      ) : null}

      <div className="mt-4 max-w-[60ch]">
        <h3 className="text-caption text-muted">{t("aqi.healthLabel")}</h3>
        <p className="mt-1 text-body-md text-body">{t(`aqi.health.${reading.category}`)}</p>
        <p className="mt-2 text-caption-sm text-muted">{t("advice.notMedical")}</p>
      </div>

      <div className="mt-6 flex flex-col gap-2 border-t border-hairline-soft pt-4 text-body-sm text-muted">
        <p className="flex items-start gap-2">
          <SourceIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0" strokeWidth={1.75} />
          <span>
            {reading.source === "openaq" && reading.station_name
              ? t("aqi.measuredAt", {
                  station: reading.station_name,
                  distance: formatNumber(reading.station_distance_km ?? 0, 1),
                })
              : t("aqi.modelEstimate")}
          </span>
        </p>
        <p className="flex flex-wrap items-center gap-2">
          <Clock aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.75} />
          <span>
            {t("aqi.updated", {
              time: formatRelative(reading.observed_at),
              clock: formatHour(reading.observed_at, timeZone),
            })}
          </span>
          {reading.is_stale ? (
            <span className="rounded-xs border border-ink px-2 py-0.5 text-caption-sm text-ink">
              {reading.source === "openaq" ? t("aqi.staleStation") : t("aqi.stale")}
            </span>
          ) : null}
        </p>
      </div>

      {why.length > 0 ? (
        <div className="mt-4">
          <h3 className="text-caption text-ink">{t("aqi.whyTitle")}</h3>
          <ul className="mt-1 list-disc pl-5 text-body-sm text-body">
            {why.map((code) => (
              <li key={code}>{t(`aqi.why.${code}`)}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
