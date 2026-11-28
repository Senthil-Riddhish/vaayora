import { Info } from "lucide-react";
import { useTranslation } from "react-i18next";

/** The "not medical advice" line every health-related plan carries. */
export function Disclaimer({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <p className={`flex items-start gap-2 text-caption-sm text-muted ${className}`}>
      <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0" strokeWidth={1.75} />
      <span className="max-w-[70ch]">{t("disclaimer.text")}</span>
    </p>
  );
}
