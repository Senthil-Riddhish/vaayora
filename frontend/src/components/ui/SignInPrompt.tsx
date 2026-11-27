import { Lock } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router";

import { ButtonLink } from "./Button";

/** Shown instead of family/personal content to signed-out visitors; returns them here after. */
export function SignInPrompt({
  message,
  headingLevel = 2,
}: {
  message: string;
  /** Match the surrounding outline (e.g. 3 inside a Settings section). */
  headingLevel?: 2 | 3;
}) {
  const Heading = headingLevel === 3 ? "h3" : "h2";
  const { t } = useTranslation();
  const { pathname, search } = useLocation();
  const returnTo = encodeURIComponent(pathname + search);

  return (
    <div className="flex flex-col items-center rounded-md border border-hairline px-6 py-12 text-center tablet:px-12">
      <span className="flex size-14 items-center justify-center rounded-full bg-surface-strong">
        <Lock aria-hidden="true" className="size-6 text-ink" strokeWidth={1.75} />
      </span>
      <Heading className="mt-5 text-title-md text-ink">{t("signInPrompt.title")}</Heading>
      <p className="mt-2 max-w-[52ch] text-body-sm text-muted">{message}</p>
      <div className="mt-6">
        <ButtonLink to={`/login?returnTo=${returnTo}`}>{t("signInPrompt.button")}</ButtonLink>
      </div>
    </div>
  );
}
