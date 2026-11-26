import { ArrowRight, Clock, ShieldCheck, Sprout, UsersRound, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ButtonLink } from "../components/ui/Button";
import { useDocumentTitle } from "../lib/useDocumentTitle";

interface Benefit {
  icon: LucideIcon;
  titleKey:
    | "landing.perPersonTitle"
    | "landing.bestTimeTitle"
    | "landing.maskSchoolTitle"
    | "landing.impactTitle";
  bodyKey:
    | "landing.perPersonBody"
    | "landing.bestTimeBody"
    | "landing.maskSchoolBody"
    | "landing.impactBody";
}

const BENEFITS: readonly Benefit[] = [
  { icon: UsersRound, titleKey: "landing.perPersonTitle", bodyKey: "landing.perPersonBody" },
  { icon: Clock, titleKey: "landing.bestTimeTitle", bodyKey: "landing.bestTimeBody" },
  { icon: ShieldCheck, titleKey: "landing.maskSchoolTitle", bodyKey: "landing.maskSchoolBody" },
  { icon: Sprout, titleKey: "landing.impactTitle", bodyKey: "landing.impactBody" },
];

/** First panel for signed-out visitors (docs/FRONTEND_PLAN.md §4.1). Live AQI card arrives in P2. */
export default function Landing() {
  const { t } = useTranslation();
  useDocumentTitle();

  return (
    <div className="mx-auto w-full max-w-content px-4 tablet:px-6 desktop:px-10">
      <section className="grid items-center gap-10 py-16 desktop:grid-cols-[minmax(0,1fr)_auto] desktop:py-section">
        <div className="max-w-[40rem]">
          <h1 className="text-display-xl text-ink">{t("landing.title")}</h1>
          <p className="mt-4 max-w-[60ch] text-body-md text-body">{t("landing.subtitle")}</p>
          <div className="mt-8">
            <ButtonLink to="/login" icon={<ArrowRight aria-hidden="true" className="size-5" />}>
              {t("landing.cta")}
            </ButtonLink>
          </div>
        </div>
        <img
          src="/brand/logo-full.png"
          alt={t("app.name")}
          width={200}
          height={160}
          className="hidden h-40 w-auto desktop:block"
        />
      </section>

      <section aria-labelledby="helps-title" className="border-t border-hairline-soft py-section">
        <h2 id="helps-title" className="text-display-sm text-ink">
          {t("landing.helpsTitle")}
        </h2>
        <ul className="mt-8 grid gap-4 tablet:grid-cols-2 desktop:grid-cols-4">
          {BENEFITS.map(({ icon: Icon, titleKey, bodyKey }) => (
            <li key={titleKey} className="rounded-md border border-hairline p-6">
              <span className="flex size-10 items-center justify-center rounded-full bg-surface-strong">
                <Icon aria-hidden="true" className="size-5 text-ink" strokeWidth={1.75} />
              </span>
              <h3 className="mt-4 text-title-md text-ink">{t(titleKey)}</h3>
              <p className="mt-2 text-body-sm text-muted">{t(bodyKey)}</p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
