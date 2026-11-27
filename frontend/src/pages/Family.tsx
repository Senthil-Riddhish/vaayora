import { useTranslation } from "react-i18next";

import { FamilyManager } from "../components/family/FamilyManager";
import { SetupCard } from "../components/family/SetupCard";
import { SignedInOnly } from "../components/layout/SignedInOnly";
import { ErrorState } from "../components/ui/ErrorState";
import { PageContainer } from "../components/ui/PageContainer";
import { PageSkeleton } from "../components/ui/PageSkeleton";
import { useMe } from "../lib/family";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export default function Family() {
  const { t } = useTranslation();
  useDocumentTitle(t("family.pageTitle"));
  return (
    <PageContainer title={t("family.title")}>
      <SignedInOnly message={t("signInPrompt.family")}>
        <FamilyContent />
      </SignedInOnly>
    </PageContainer>
  );
}

function FamilyContent() {
  const me = useMe();
  if (me.isPending) return <PageSkeleton />;
  if (me.isError) return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  // Members can only be stored after agreeing to the current privacy terms.
  if (!me.data.consent?.is_current) return <SetupCard me={me.data} />;
  return <FamilyManager healthConsent={me.data.consent.health} />;
}
