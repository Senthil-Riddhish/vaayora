import { Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

/** A line written by the AI, always marked as such (icon + words for screen readers). */
export function AiText({ text, className = "" }: { text: string; className?: string }) {
  const { t } = useTranslation();
  return (
    <p className={`flex items-start gap-1.5 ${className}`}>
      <Sparkles
        aria-hidden="true"
        className="mt-1 size-3.5 shrink-0 text-muted"
        strokeWidth={1.75}
      />
      <span>
        <span className="sr-only">{t("memberPlan.aiShort")}: </span>
        {text}
      </span>
    </p>
  );
}
