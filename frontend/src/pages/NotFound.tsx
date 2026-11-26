import { useTranslation } from "react-i18next";

import { ButtonLink } from "../components/ui/Button";
import { PageContainer } from "../components/ui/PageContainer";
import { useAuth } from "../lib/auth";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export default function NotFound() {
  const { t } = useTranslation();
  useDocumentTitle(t("notFound.pageTitle"));
  const { status } = useAuth();
  return (
    <PageContainer title={t("notFound.title")} width="reading">
      <p className="text-body-md text-body">{t("notFound.body")}</p>
      <div className="mt-8">
        <ButtonLink to={status === "signedIn" ? "/dashboard" : "/"} variant="secondary">
          {t("notFound.home")}
        </ButtonLink>
      </div>
    </PageContainer>
  );
}
