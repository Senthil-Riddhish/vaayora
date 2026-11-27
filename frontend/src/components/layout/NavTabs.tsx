import { useTranslation } from "react-i18next";
import { NavLink } from "react-router";

import { NAV_ITEMS } from "./navItems";

/** design: product-tab — ink + 2px underline when active, muted when inactive. */
export function NavTabs() {
  const { t } = useTranslation();
  return (
    <nav aria-label={t("nav.mainLabel")} className="hidden flex-1 justify-center tablet:flex">
      <ul className="flex items-stretch gap-1 desktop:gap-4">
        {NAV_ITEMS.map(({ to, labelKey, icon: Icon }) => (
          <li key={to} className="flex">
            <NavLink
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                [
                  "relative flex h-20 items-center gap-2 px-3 text-nav-link transition-colors duration-150",
                  "after:absolute after:inset-x-3 after:bottom-4 after:h-0.5 after:rounded-full",
                  isActive ? "text-ink after:bg-ink" : "text-muted hover:text-ink",
                ].join(" ")
              }
            >
              <Icon aria-hidden="true" className="hidden size-5 desktop:block" strokeWidth={1.75} />
              <span>{t(labelKey)}</span>
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
