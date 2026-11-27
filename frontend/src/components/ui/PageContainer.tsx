import type { ReactNode } from "react";

interface PageContainerProps {
  title?: string;
  subtitle?: string;
  width?: "content" | "reading";
  children: ReactNode;
}

/** Standard page frame: centred column, design gutters, one h1 per page. */
export function PageContainer({
  title,
  subtitle,
  width = "content",
  children,
}: PageContainerProps) {
  const max = width === "reading" ? "max-w-reading" : "max-w-content";
  return (
    <div className={`mx-auto w-full ${max} px-4 py-10 tablet:px-6 desktop:px-10`}>
      {title ? (
        <header className="mb-8">
          <h1 className="text-display-xl text-ink">{title}</h1>
          {subtitle ? <p className="mt-1 text-body-md text-muted">{subtitle}</p> : null}
        </header>
      ) : null}
      {children}
    </div>
  );
}
