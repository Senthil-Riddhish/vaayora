import { useTranslation } from "react-i18next";

import type { Category } from "../../lib/api";
import { AQI_STYLE } from "./aqiStyle";

/** AQI category as colour swatch + icon + word (never colour alone). */
export function CategoryBadge({
  category,
  size = "md",
}: {
  category: Category;
  size?: "md" | "lg";
}) {
  const { t } = useTranslation();
  const { swatch, icon: Icon } = AQI_STYLE[category];
  const large = size === "lg";
  return (
    <span className="inline-flex items-center gap-2">
      <span
        aria-hidden="true"
        className={`${swatch} ${large ? "size-4" : "size-3"} shrink-0 rounded-full ring-1 ring-scrim/15`}
      />
      <Icon
        aria-hidden="true"
        className={`${large ? "size-6" : "size-4"} shrink-0 text-ink`}
        strokeWidth={1.75}
      />
      <span className={large ? "text-title-md text-ink" : "text-body-sm text-ink"}>
        {t(`aqi.category.${category}`)}
      </span>
    </span>
  );
}
