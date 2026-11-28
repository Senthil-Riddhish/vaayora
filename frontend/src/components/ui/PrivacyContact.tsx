import { useTranslation } from "react-i18next";

const EMAIL = import.meta.env.VITE_PRIVACY_CONTACT_EMAIL?.trim() ?? "";

/** "Questions about your data: …" (only when a contact address is configured). */
export function PrivacyContact({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(EMAIL)) return null;
  return (
    <p className={className}>
      {t("privacy.contact")}{" "}
      <a href={`mailto:${EMAIL}`} className="text-ink underline underline-offset-4">
        {EMAIL}
      </a>
    </p>
  );
}
