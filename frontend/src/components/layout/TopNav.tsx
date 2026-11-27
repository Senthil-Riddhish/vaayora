import { useTranslation } from "react-i18next";
import { useLocation } from "react-router";

import { useAuth } from "../../lib/auth";
import { ButtonLink } from "../ui/Button";
import { AccountMenu } from "./AccountMenu";
import { LanguageSelector } from "./LanguageSelector";
import { Logo } from "./Logo";
import { MobileNav } from "./MobileNav";
import { NavTabs } from "./NavTabs";

/** design: top-nav — 80px, white, 1px bottom hairline. */
export function TopNav() {
  const { t } = useTranslation();
  const { status } = useAuth();
  const { pathname } = useLocation();
  const signedIn = status === "signedIn";
  const onAuthPage = pathname.startsWith("/login") || pathname.startsWith("/reset-password");

  return (
    <header className="sticky top-0 z-40 border-b border-hairline bg-canvas">
      <div className="relative mx-auto flex h-20 max-w-content items-center gap-3 px-4 tablet:px-6 desktop:px-10">
        <Logo to="/" />
        <NavTabs />
        <div className="ml-auto flex items-center gap-2 tablet:gap-3">
          <LanguageSelector />
          {signedIn ? (
            <>
              <AccountMenu />
              <MobileNav />
            </>
          ) : status === "signedOut" ? (
            <>
              {onAuthPage || pathname === "/" ? null : (
                // Hidden on home (the welcome strip offers sign-in) and on auth pages.
                // Wrapper does the hiding: the button's own inline-flex would override `hidden`.
                // Outline style keeps Rausch for the page's main call to action.
                <span className="hidden tablet:block">
                  <ButtonLink to="/login" size="sm" variant="secondary">
                    {t("account.signIn")}
                  </ButtonLink>
                </span>
              )}
              <MobileNav />
            </>
          ) : null}
        </div>
      </div>
    </header>
  );
}
