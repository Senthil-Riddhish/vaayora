import { Wind } from "lucide-react";
import { useTranslation } from "react-i18next";

import { EmptyState } from "../components/ui/EmptyState";
import { PageContainer } from "../components/ui/PageContainer";
import { currentLanguage, locale } from "../i18n";
import { useDocumentTitle } from "../lib/useDocumentTitle";

export function greetingKey(hour: number) {
  if (hour < 12) return "dashboard.greetingMorning" as const;
  if (hour < 17) return "dashboard.greetingAfternoon" as const;
  return "dashboard.greetingEvening" as const;
}

/** P1 shell. AQI card, advice, forecast and family cards arrive in P2–P4. */
export default function Dashboard() {
  const { t } = useTranslation();
  useDocumentTitle(t("dashboard.pageTitle"));
  const now = new Date();
  const today = new Intl.DateTimeFormat(locale(currentLanguage()), {
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(now);

  return (
    <PageContainer title={t(greetingKey(now.getHours()))} subtitle={today}>
      <EmptyState icon={Wind} title={t("dashboard.emptyTitle")} body={t("dashboard.emptyBody")} />
    </PageContainer>
  );
}
