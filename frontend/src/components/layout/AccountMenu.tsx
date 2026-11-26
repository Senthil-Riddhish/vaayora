import { LogOut, Settings } from "lucide-react";
import { useCallback, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";

import { useAuth } from "../../lib/auth";
import { useDismiss } from "./useDismiss";

/** Circle with the user's initial; opens Settings and Sign out (desktop and tablet). */
export function AccountMenu() {
  const { t } = useTranslation();
  const { session, signOut } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(open, close, containerRef, triggerRef);

  const email = session?.user.email ?? "";
  const initial = (email.trim()[0] ?? "?").toUpperCase();

  const onSignOut = async () => {
    setOpen(false);
    await signOut();
    void navigate("/", { replace: true });
  };

  return (
    <div ref={containerRef} className="relative hidden tablet:block">
      <button
        ref={triggerRef}
        type="button"
        aria-label={t("account.menuLabel")}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className="flex size-11 items-center justify-center rounded-full border border-hairline bg-canvas text-title-md text-ink transition-shadow duration-150 hover:shadow-float"
      >
        <span aria-hidden="true">{initial}</span>
      </button>

      {open ? (
        <div
          id={panelId}
          className="absolute right-0 top-14 z-50 w-64 rounded-md border border-hairline bg-canvas py-2 shadow-float"
        >
          {email ? (
            <p className="truncate px-4 pb-2 text-body-sm text-muted" title={email}>
              {t("account.signedInAs", { email })}
            </p>
          ) : null}
          <ul className="border-t border-hairline-soft pt-2">
            <li>
              <Link
                to="/settings"
                onClick={close}
                className="flex min-h-11 items-center gap-3 px-4 text-body-md text-ink hover:bg-surface-soft"
              >
                <Settings aria-hidden="true" className="size-5" strokeWidth={1.75} />
                {t("account.settings")}
              </Link>
            </li>
            <li>
              <button
                type="button"
                onClick={() => void onSignOut()}
                className="flex min-h-11 w-full items-center gap-3 px-4 text-left text-body-md text-ink hover:bg-surface-soft"
              >
                <LogOut aria-hidden="true" className="size-5" strokeWidth={1.75} />
                {t("account.signOut")}
              </button>
            </li>
          </ul>
        </div>
      ) : null}
    </div>
  );
}
