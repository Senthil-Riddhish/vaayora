import { Users } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { Me } from "../../lib/api";
import { ButtonLink } from "../ui/Button";

/** Invitation to the optional family setup (shown until consent + home + 1 member exist). */
export function SetupCard({ me, headingLevel = 2 }: { me: Me; headingLevel?: 2 | 3 }) {
  const { t } = useTranslation();
  const Heading = headingLevel === 3 ? "h3" : "h2";
  const reconsent = Boolean(me.consent && !me.consent.is_current);
  const started = Boolean(me.consent?.is_current);
  return (
    <section className="flex flex-col gap-4 rounded-md border border-hairline p-6 tablet:flex-row tablet:items-center tablet:justify-between tablet:p-8">
      <div className="flex items-start gap-4">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-surface-strong">
          <Users aria-hidden="true" className="size-5 text-ink" strokeWidth={1.75} />
        </span>
        <div className="max-w-[60ch]">
          <Heading className="text-title-md text-ink">{t("setup.title")}</Heading>
          <p className="mt-1 text-body-sm text-body">
            {reconsent ? t("setup.reconsent") : t("setup.body")}
          </p>
        </div>
      </div>
      <ButtonLink to="/onboarding" wrap className="shrink-0">
        {started ? t("setup.continueCta") : t("setup.cta")}
      </ButtonLink>
    </section>
  );
}
