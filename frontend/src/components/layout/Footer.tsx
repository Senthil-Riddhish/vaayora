import { useTranslation } from "react-i18next";

/** design: footer-light + legal-band — white, hairline above, muted caption text. */
export function Footer() {
  const { t } = useTranslation();
  return (
    <footer className="border-t border-hairline bg-canvas">
      <div className="mx-auto flex max-w-content flex-col gap-2 px-4 py-8 text-caption-sm text-muted tablet:flex-row tablet:items-center tablet:justify-between tablet:px-6 desktop:px-10">
        <div className="flex flex-col gap-1">
          <p>{t("footer.dataSources")}</p>
          <p>{t("footer.notMedicalAdvice")}</p>
        </div>
        <p>{t("footer.copyright", { year: new Date().getFullYear() })}</p>
      </div>
    </footer>
  );
}
