import { useTranslation } from "react-i18next";
import { Link } from "react-router";

/** Logo mark + name. The name is hidden on tablet widths to make room for the tabs. */
export function Logo({ to }: { to: string }) {
  const { t } = useTranslation();
  return (
    <Link
      to={to}
      aria-label={t("app.homeLink")}
      className="flex min-h-11 shrink-0 items-center gap-2 rounded-sm"
    >
      <img src="/brand/logo-mark.png" alt="" width={51} height={32} className="h-8 w-auto" />
      <span
        aria-hidden="true"
        className="text-display-sm text-ink tablet:max-desktop:hidden max-[359px]:hidden"
      >
        {t("app.name")}
      </span>
    </Link>
  );
}
