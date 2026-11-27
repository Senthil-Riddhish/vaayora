import { useTranslation } from "react-i18next";

import { LanguageSelector } from "../components/layout/LanguageSelector";
import { PageContainer } from "../components/ui/PageContainer";
import { useAuth } from "../lib/auth";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export default function Settings() {
  const { t } = useTranslation();
  useDocumentTitle(t("settings.pageTitle"));
  const { session } = useAuth();

  return (
    <PageContainer title={t("settings.title")} width="reading">
      <div className="flex flex-col divide-y divide-hairline-soft">
        <section aria-labelledby="settings-language" className="pb-8">
          <h2 id="settings-language" className="text-title-md text-ink">
            {t("settings.languageTitle")}
          </h2>
          <p className="mt-1 text-body-sm text-muted">{t("settings.languageBody")}</p>
          <div className="mt-4">
            <LanguageSelector />
          </div>
        </section>
        <section aria-labelledby="settings-account" className="py-8">
          <h2 id="settings-account" className="text-title-md text-ink">
            {t("settings.accountTitle")}
          </h2>
          {session?.user.email ? (
            <p className="mt-1 text-body-md text-body">{session.user.email}</p>
          ) : null}
          <p className="mt-4 text-body-sm text-muted">{t("settings.moreSoon")}</p>
        </section>
      </div>
    </PageContainer>
  );
}
