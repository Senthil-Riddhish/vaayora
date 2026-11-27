import { MessageCircle } from "lucide-react";
import { useTranslation } from "react-i18next";

import { EmptyState } from "../components/ui/EmptyState";
import { PageContainer } from "../components/ui/PageContainer";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export default function Chat() {
  const { t } = useTranslation();
  useDocumentTitle(t("chat.pageTitle"));
  return (
    <PageContainer title={t("chat.title")}>
      <EmptyState icon={MessageCircle} title={t("chat.emptyTitle")} body={t("chat.emptyBody")} />
    </PageContainer>
  );
}
