import { Loader } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api } from "../../lib/api";

const SLOW_AFTER_MS = 3000;
// Render needs up to about a minute; after this the pages' own error states take over.
const GIVE_UP_AFTER_MS = 90_000;

/**
 * The free Render service sleeps after 15 idle minutes; the first request can take up to a
 * minute. When the server hasn't answered a light health check within 3 s, say so calmly
 * instead of leaving people staring at loading placeholders. Hidden once it answers (or after
 * 90 s, if the connection stalls). It floats at the bottom so the page never shifts.
 */
export function ServerWaking() {
  const { t } = useTranslation();
  const [waking, setWaking] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let answered = false;
    const timer = window.setTimeout(() => {
      if (!answered) setWaking(true);
    }, SLOW_AFTER_MS);
    const giveUp = window.setTimeout(() => {
      controller.abort();
      setWaking(false);
    }, GIVE_UP_AFTER_MS);
    void api
      .health(controller.signal)
      .catch(() => undefined) // a real outage is explained by each page's error state
      .finally(() => {
        answered = true;
        window.clearTimeout(timer);
        window.clearTimeout(giveUp);
        if (!controller.signal.aborted) setWaking(false);
      });
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      window.clearTimeout(giveUp);
    };
  }, []);

  return (
    <div aria-live="polite">
      {waking ? (
        <p className="fixed inset-x-0 bottom-0 z-40 flex items-center justify-center gap-2 border-t border-hairline bg-surface-soft px-4 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] text-center text-body-sm text-ink">
          <Loader
            aria-hidden="true"
            className="size-4 shrink-0 motion-safe:animate-spin"
            strokeWidth={1.75}
          />
          {t("common.serverWaking")}
        </p>
      ) : null}
    </div>
  );
}
