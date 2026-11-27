import { useTranslation } from "react-i18next";

import type { Pollutant, PollutantValue } from "../../lib/api";
import { formatNumber } from "../../lib/format";

const ORDER: readonly Pollutant[] = ["pm2_5", "pm10", "no2", "so2", "co", "o3"];
const EIGHT_HOUR = new Set<Pollutant>(["co", "o3"]);

/** Six CPCB pollutants with units and averaging period; the dominant one is marked. */
export function PollutantGrid({
  pollutants,
  dominant,
}: {
  pollutants: PollutantValue[];
  dominant: Pollutant;
}) {
  const { t } = useTranslation();
  const byName = new Map(pollutants.map((p) => [p.pollutant, p]));

  return (
    <section aria-labelledby="pollutants-title">
      <h2 id="pollutants-title" className="text-display-sm text-ink">
        {t("pollutants.title")}
      </h2>
      <ul className="mt-4 grid grid-cols-2 gap-3 tablet:grid-cols-3 desktop:grid-cols-6">
        {ORDER.map((name) => {
          const value = byName.get(name);
          const isMain = name === dominant && value !== undefined;
          return (
            <li
              key={name}
              className={`flex flex-col rounded-md border p-4 ${isMain ? "border-ink" : "border-hairline"}`}
            >
              <span className="text-title-sm text-ink">{t(`pollutants.${name}`)}</span>
              {value ? (
                <>
                  <span className="mt-2 text-display-sm text-ink">
                    {formatNumber(value.concentration, value.unit === "mgm3" ? 1 : 0)}
                    <span className="ml-1 text-body-sm text-muted">
                      {t(`pollutants.${value.unit}`)}
                    </span>
                  </span>
                  <span className="mt-1 text-caption-sm text-muted">
                    {EIGHT_HOUR.has(name) ? t("pollutants.max8") : t("pollutants.avg24")}
                  </span>
                  {isMain ? (
                    <span className="mt-2 self-start rounded-xs bg-ink px-2 py-0.5 text-caption-sm text-canvas">
                      {t("pollutants.main")}
                    </span>
                  ) : null}
                </>
              ) : (
                <span className="mt-2 text-body-sm text-muted">{t("pollutants.notMeasured")}</span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
