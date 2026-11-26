import { useTranslation } from "react-i18next";

/** Placeholder in the shape of a page while code or data loads (no full-page spinners). */
export function PageSkeleton() {
  const { t } = useTranslation();
  return (
    <div
      aria-busy="true"
      className="mx-auto w-full max-w-content px-4 py-10 tablet:px-6 desktop:px-10"
    >
      <span className="sr-only" role="status">
        {t("common.loading")}
      </span>
      <div aria-hidden="true" className="flex flex-col gap-4 motion-safe:animate-pulse">
        <div className="h-8 w-64 max-w-full rounded-sm bg-surface-strong" />
        <div className="h-4 w-96 max-w-full rounded-sm bg-surface-strong" />
        <div className="mt-6 h-48 w-full rounded-md bg-surface-soft" />
      </div>
    </div>
  );
}
