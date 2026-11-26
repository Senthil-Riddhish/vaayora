import { Leaf } from "lucide-react";
import { useTranslation } from "react-i18next";

import { EmptyState } from "../components/ui/EmptyState";
import { PageContainer } from "../components/ui/PageContainer";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export default function Impact() {
  const { t } = useTranslation();
  useDocumentTitle(t("impact.pageTitle"));
  return (
    <PageContainer title={t("impact.title")}>
      <EmptyState icon={Leaf} title={t("impact.emptyTitle")} body={t("impact.emptyBody")} />
    </PageContainer>
  );
}
