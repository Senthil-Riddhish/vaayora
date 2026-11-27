import { Sun } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { Category, DayOutlook } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { formatHour, formatNumber } from "../../lib/format";
import { ButtonLink } from "../ui/Button";
import { CategoryBadge } from "./CategoryBadge";

const STILL_BAD: ReadonlySet<Category> = new Set(["poor", "very_poor", "severe"]);

interface AdviceCardProps {
  day: "today" | "tomorrow";
  outlook: DayOutlook | undefined;
  /** Category the general tip is based on: now for today, the day's worst for tomorrow. */
  category: Category | null;
  timeZone: string;
  /** When the forecast was fetched (source + timestamp rule). */
  fetchedAt: string;
}

/** General, non-personal advice for the chosen day (family plans arrive with sign-in, P4). */
export function AdviceCard({ day, outlook, category, timeZone, fetchedAt }: AdviceCardProps) {
  const { t } = useTranslation();
  const { status } = useAuth();
  const best = outlook?.best_window;

  return (
    <section
      aria-labelledby="advice-title"
      className="flex h-full flex-col rounded-md border border-hairline p-6 tablet:p-8"
    >
      <h2 id="advice-title" className="text-title-md text-ink">
        {day === "today" ? t("advice.titleToday") : t("advice.titleTomorrow")}
      </h2>

      {category ? (
        <p className="mt-3 text-body-md text-body">{t(`advice.tip.${category}`)}</p>
      ) : null}

      <div className="mt-6">
        <h3 className="flex items-center gap-2 text-caption text-muted">
          <Sun aria-hidden="true" className="size-4" strokeWidth={1.75} />
          {t("advice.bestTime")}
        </h3>
        {best ? (
          <>
            <p className="mt-1 text-display-sm text-ink">
              {t("advice.bestTimeValue", {
                start: formatHour(best.start, timeZone),
                end: formatHour(best.end, timeZone),
              })}
            </p>
            <p className="mt-1 text-body-sm text-muted">
              {t("advice.bestTimeAqi", {
                aqi: formatNumber(best.mean_aqi),
                category: t(`aqi.category.${best.category}`),
              })}
            </p>
            {STILL_BAD.has(best.category) ? (
              <p className="mt-2 text-body-sm text-ink">
                {t("advice.windowStillBad", { category: t(`aqi.category.${best.category}`) })}
              </p>
            ) : null}
          </>
        ) : (
          <p className="mt-1 text-body-sm text-muted">
            {outlook?.no_window_reason === "past" ? t("advice.noWindowPast") : t("advice.noWindow")}
          </p>
        )}
      </div>

      {outlook?.max_aqi != null && outlook.max_category ? (
        <div className="mt-5">
          <h3 className="text-caption text-muted">{t("advice.peak")}</h3>
          <p className="mt-1 flex flex-wrap items-center gap-3">
            <span className="text-title-md text-ink">{formatNumber(outlook.max_aqi)}</span>
            <CategoryBadge category={outlook.max_category} />
          </p>
        </div>
      ) : null}

      <p className="mt-5 text-caption-sm text-muted">
        {t("advice.source", { clock: formatHour(fetchedAt, timeZone) })}
      </p>

      <div className="mt-auto pt-6">
        {status === "signedOut" ? (
          <ButtonLink to="/login" variant="secondary" size="sm" wrap className="mb-4 w-full">
            {t("advice.familyCta")}
          </ButtonLink>
        ) : null}
        <p className="text-caption-sm text-muted">{t("advice.notMedical")}</p>
      </div>
    </section>
  );
}
