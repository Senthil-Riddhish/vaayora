import { Clock, Lock, Route, Shield } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import type { Member } from "../../lib/api";
import { Button } from "../ui/Button";

interface Props {
  member: Member;
  onEdit?: () => void;
  onRemove?: () => void;
  headingLevel?: 3 | 4;
}

/** design: card — letter avatar, nickname, age group, routine, mask, private health note. */
export function MemberCard({ member, onEdit, onRemove, headingLevel = 3 }: Props) {
  const { t } = useTranslation();
  const nameId = useId();
  const Heading = `h${headingLevel}` as const;
  // Array.from keeps emoji / surrogate pairs whole.
  const initial = (Array.from(member.nickname.trim())[0] ?? "?").toUpperCase();
  const name = member.nickname;

  return (
    <article
      aria-labelledby={nameId}
      className="flex h-full flex-col rounded-md border border-hairline bg-canvas p-6"
    >
      <div className="flex items-center gap-4">
        <span
          aria-hidden="true"
          className="flex size-12 shrink-0 items-center justify-center rounded-full bg-surface-strong text-title-md text-ink"
        >
          {initial}
        </span>
        <div className="min-w-0">
          <Heading id={nameId} className="break-words text-title-md text-ink">
            {name}
          </Heading>
          <p className="text-body-sm text-muted">{t(`ageBand.${member.age_band}`)}</p>
        </div>
      </div>

      <ul className="mt-5 flex flex-col gap-2 text-body-sm text-body">
        <li className="flex items-center gap-2">
          <Route aria-hidden="true" className="size-4 shrink-0 text-muted" strokeWidth={1.75} />
          {member.commute_mode === "none" || member.commute_minutes === 0
            ? t(`commute.${member.commute_mode}`)
            : t("family.commuteMinutes", {
                mode: t(`commute.${member.commute_mode}`),
                count: member.commute_minutes,
              })}
        </li>
        <li className="flex items-center gap-2">
          <Clock aria-hidden="true" className="size-4 shrink-0 text-muted" strokeWidth={1.75} />
          {t("family.outdoorMinutes", { count: member.outdoor_minutes })}
        </li>
        <li className="flex items-center gap-2">
          <Shield aria-hidden="true" className="size-4 shrink-0 text-muted" strokeWidth={1.75} />
          {t(`mask.${member.mask_type}`)}
        </li>
        {member.conditions.length ? (
          <li className="flex items-start gap-2">
            <Lock
              aria-hidden="true"
              className="mt-0.5 size-4 shrink-0 text-muted"
              strokeWidth={1.75}
            />
            {t("family.healthPrivate", {
              list: member.conditions.map((c) => t(`condition.${c}`)).join(", "),
            })}
          </li>
        ) : null}
      </ul>

      {onEdit || onRemove ? (
        <div className="mt-auto flex gap-2 pt-6">
          {onEdit ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={onEdit}
              aria-label={t("family.editLabel", { name })}
            >
              {t("family.edit")}
            </Button>
          ) : null}
          {onRemove ? (
            <Button
              variant="tertiary"
              size="sm"
              onClick={onRemove}
              aria-label={t("family.removeLabel", { name })}
            >
              {t("family.remove")}
            </Button>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
