import { Suspense, useEffect, useRef, type RefObject } from "react";
import { useTranslation } from "react-i18next";
import { Outlet, useLocation } from "react-router";

import { PageSkeleton } from "../ui/PageSkeleton";
import { Footer } from "./Footer";
import { LanguageProfileSync } from "./LanguageProfileSync";
import { ServerWaking } from "./ServerWaking";
import { TopNav } from "./TopNav";

/**
 * After client-side navigation, move focus to <main> so keyboard and screen-reader users start
 * at the new page (and focus never drops to <body> when the clicked link unmounts).
 * Skipped on first load so the browser's normal start position is kept.
 */
function useFocusMainOnNavigate(mainRef: RefObject<HTMLElement | null>): void {
  const { pathname } = useLocation();
  const previous = useRef(pathname);
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    mainRef.current?.focus({ preventScroll: false });
  }, [pathname, mainRef]);
}

export function RootLayout() {
  const { t } = useTranslation();
  const mainRef = useRef<HTMLElement>(null);
  useFocusMainOnNavigate(mainRef);

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-sm focus:bg-ink focus:px-4 focus:py-3 focus:text-canvas"
      >
        {t("common.skipToContent")}
      </a>
      <LanguageProfileSync />
      <TopNav />
      <ServerWaking />
      {/* At least one screen tall: the footer starts below the fold, so it never jumps into
          view while a page or its data loads (layout shift). */}
      <main ref={mainRef} id="main" tabIndex={-1} className="min-h-dvh flex-1 focus:outline-none">
        <Suspense fallback={<PageSkeleton />}>
          <Outlet />
        </Suspense>
      </main>
      <Footer />
    </div>
  );
}
