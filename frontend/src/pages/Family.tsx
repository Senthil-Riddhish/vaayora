import { Users } from "lucide-react";
import { useTranslation } from "react-i18next";

import { EmptyState } from "../components/ui/EmptyState";
import { PageContainer } from "../components/ui/PageContainer";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export default function Family() {
  const { t } = useTranslation();
  useDocumentTitle(t("family.pageTitle"));
  return (
    <PageContainer title={t("family.title")}>
      <EmptyState icon={Users} title={t("family.emptyTitle")} body={t("family.emptyBody")} />
    </PageContainer>
  );
}
