import { CloudOff, RefreshCw } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../../lib/api";
import { Button } from "./Button";

/** Plain-language error with one action (never raw error text). */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const { t } = useTranslation();
  const code = error instanceof ApiError ? error.code : "generic";
  return (
    <div
      role="alert"
      className="flex flex-col items-center rounded-md border border-hairline px-6 py-10 text-center"
    >
      <CloudOff aria-hidden="true" className="size-6 text-ink" strokeWidth={1.75} />
      <p className="mt-4 max-w-[52ch] text-body-md text-body">{t(`errors.${code}`)}</p>
      <Button
        variant="secondary"
        size="sm"
        className="mt-6"
        icon={<RefreshCw aria-hidden="true" className="size-4" />}
        onClick={onRetry}
      >
        {t("errors.retry")}
      </Button>
    </div>
  );
}
