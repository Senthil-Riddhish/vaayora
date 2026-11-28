import { CircleAlert, RefreshCw } from "lucide-react";
import type { Ref } from "react";
import { useTranslation } from "react-i18next";

import type { ChatMessage } from "../../lib/chat";
import { formatHour } from "../../lib/format";
import { Disclaimer } from "../plan/Disclaimer";
import { Button, ButtonLink } from "../ui/Button";
import { AnswerChart } from "./AnswerChart";

/** Chat-specific wording where the generic error text would mislead (the limit is hourly). */
function errorKey(code: string) {
  return code === "rate_limited" ? "chat.rateLimited" : (`errors.${code}` as "errors.generic");
}

/** One turn. Assistant turns show the answer, its sources and time, an optional chart and
 * the "not medical advice" line when the answer touches health. */
export function ChatMessageView({
  message,
  timeZone,
  onRetry,
  ref,
}: {
  message: ChatMessage;
  timeZone: string;
  onRetry?: (() => void) | undefined;
  ref?: Ref<HTMLLIElement> | undefined;
}) {
  const { t } = useTranslation();

  if (message.role === "user") {
    return (
      <li lang={message.language} className="flex justify-end">
        <div className="max-w-[85%] rounded-md bg-surface-strong px-4 py-3 tablet:max-w-[70%]">
          <span className="sr-only">{t("chat.you")}: </span>
          <p className="whitespace-pre-line break-words text-body-md text-ink">{message.text}</p>
        </div>
      </li>
    );
  }

  if (message.error) {
    return (
      <li ref={ref} className="max-w-[85%] tablet:max-w-[70%]">
        <p className="flex items-start gap-2 text-body-md text-error">
          <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" strokeWidth={1.75} />
          <span>
            <span className="sr-only">{t("chat.errorPrefix")} </span>
            {t(errorKey(message.error))}
          </span>
        </p>
        {onRetry && message.error !== "rate_limited" ? (
          <Button
            variant="tertiary"
            size="sm"
            className="mt-1 -ml-2"
            icon={<RefreshCw aria-hidden="true" className="size-4" />}
            onClick={onRetry}
          >
            {t("errors.retry")}
          </Button>
        ) : null}
      </li>
    );
  }

  const answer = message.answer;
  // The place's own time zone when the answer has one (chart), else the browser's.
  const tz = answer?.chart?.timezone ?? timeZone;
  return (
    <li ref={ref} lang={message.language} className="max-w-full scroll-mt-24 tablet:max-w-[85%]">
      <div className="rounded-md border border-hairline bg-canvas px-4 py-3">
        <span className="sr-only">{t("chat.assistant")}: </span>
        <p className="whitespace-pre-line break-words text-body-md text-ink">{message.text}</p>
        {answer?.sign_in_required ? (
          <ButtonLink to="/login" variant="secondary" size="sm" className="mt-3">
            {t("chat.signInCta")}
          </ButtonLink>
        ) : null}
        {answer?.chart ? <AnswerChart chart={answer.chart} /> : null}
        {answer?.sources.length ? (
          <ul className="mt-3 flex flex-col gap-1 text-caption-sm text-muted">
            {answer.sources.map((source, index) => (
              <li
                key={`${source.source}-${source.station_name ?? ""}-${index}`}
                className="flex flex-wrap gap-2"
              >
                <span>
                  {source.station_name
                    ? t("chat.sourceStation", {
                        source: t(`plans.sourceName.${source.source}`),
                        station: source.station_name,
                        clock: formatHour(source.observed_at, tz),
                      })
                    : t("chat.source", {
                        source: t(`plans.sourceName.${source.source}`),
                        clock: formatHour(source.observed_at, tz),
                      })}
                </span>
                {source.is_stale ? (
                  <span className="rounded-xs border border-ink px-2 text-ink">
                    {t("aqi.stale")}
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
        {answer?.mode === "template" ? (
          <p className="mt-2 text-caption-sm text-muted">{t("chat.modeTemplate")}</p>
        ) : null}
        {answer?.disclaimer ? <Disclaimer className="mt-3" /> : null}
      </div>
    </li>
  );
}
