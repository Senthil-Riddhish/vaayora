import { LogIn, LogOut, Menu, Settings, X } from "lucide-react";
import { useCallback, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, useNavigate } from "react-router";

import { useAuth } from "../../lib/auth";
import { NAV_ITEMS } from "./navItems";
import { useDismiss } from "./useDismiss";

const ITEM =
  "flex min-h-12 items-center gap-3 rounded-sm border-l-2 px-3 text-title-md transition-colors duration-150";

/** Below 744px: hamburger opens a sheet with the four sections, Settings and Sign in/out. */
export function MobileNav() {
  const { t } = useTranslation();
  const { signOut, status } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(open, close, containerRef, triggerRef);

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `${ITEM} ${
      isActive
        ? "border-ink bg-surface-soft font-semibold text-ink"
        : "border-transparent text-muted hover:bg-surface-soft hover:text-ink"
    }`;

  const onSignOut = async () => {
    setOpen(false);
    await signOut();
    void navigate("/", { replace: true });
  };

  return (
    <div ref={containerRef} className="tablet:hidden">
      <button
        ref={triggerRef}
        type="button"
        aria-label={t("nav.menu")}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className="flex size-11 items-center justify-center rounded-full border border-hairline bg-canvas text-ink"
      >
        {open ? (
          <X aria-hidden="true" className="size-5" />
        ) : (
          <Menu aria-hidden="true" className="size-5" />
        )}
      </button>

      {open ? (
        <nav
          id={panelId}
          aria-label={t("nav.mainLabel")}
          className="absolute inset-x-0 top-20 z-50 max-h-[calc(100dvh-5rem)] overflow-y-auto border-b border-hairline bg-canvas px-4 pb-4 pt-2 shadow-float"
        >
          <ul className="flex flex-col gap-1">
            {NAV_ITEMS.map(({ to, labelKey, icon: Icon }) => (
              <li key={to}>
                <NavLink to={to} end={to === "/"} onClick={close} className={linkClass}>
                  <Icon aria-hidden="true" className="size-5" strokeWidth={1.75} />
                  {t(labelKey)}
                </NavLink>
              </li>
            ))}
          </ul>
          <ul className="mt-2 flex flex-col gap-1 border-t border-hairline-soft pt-2">
            <li>
              <NavLink to="/settings" onClick={close} className={linkClass}>
                <Settings aria-hidden="true" className="size-5" strokeWidth={1.75} />
                {t("account.settings")}
              </NavLink>
            </li>
            <li>
              {status === "signedIn" ? (
                <button
                  type="button"
                  onClick={() => void onSignOut()}
                  className={`${ITEM} w-full border-transparent text-left text-muted hover:bg-surface-soft hover:text-ink`}
                >
                  <LogOut aria-hidden="true" className="size-5" strokeWidth={1.75} />
                  {t("account.signOut")}
                </button>
              ) : (
                <NavLink to="/login" onClick={close} className={linkClass}>
                  <LogIn aria-hidden="true" className="size-5" strokeWidth={1.75} />
                  {t("account.signIn")}
                </NavLink>
              )}
            </li>
          </ul>
        </nav>
      ) : null}
    </div>
  );
}
