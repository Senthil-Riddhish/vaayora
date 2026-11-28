import { useTranslation } from "react-i18next";
import { NavLink } from "react-router";

import type { Member } from "../../lib/api";

/** Move between family members' plans without going back to the Family page. */
export function MemberSwitcher({ members, currentId }: { members: Member[]; currentId: string }) {
  const { t } = useTranslation();
  if (members.length < 2) return null;
  return (
    <nav aria-label={t("memberPlan.switcherLabel")} className="overflow-x-auto">
      <ul className="flex gap-2 p-1">
        {members.map((m) => {
          const current = m.id === currentId;
          return (
            <li key={m.id} className="shrink-0">
              <NavLink
                to={`/family/${encodeURIComponent(m.id)}/plan`}
                aria-current={current ? "page" : undefined}
                className={`inline-flex min-h-11 items-center rounded-full border px-4 text-button-sm transition-colors duration-150 motion-reduce:transition-none ${
                  current
                    ? "border-ink bg-ink text-canvas"
                    : "border-muted-soft bg-canvas text-ink hover:border-ink"
                }`}
              >
                {m.nickname}
              </NavLink>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
