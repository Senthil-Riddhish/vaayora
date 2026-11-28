import { Plus, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import { ApiError, type Member } from "../../lib/api";
import { useDeleteMember, useMembers } from "../../lib/family";
import { Button } from "../ui/Button";
import { ActionRow, Dialog } from "../ui/Dialog";
import { EmptyState } from "../ui/EmptyState";
import { ErrorState } from "../ui/ErrorState";
import { MemberCard } from "./MemberCard";
import { MemberForm } from "./MemberForm";

const MAX_MEMBERS = 10;

type Editing = { mode: "add" } | { mode: "edit"; member: Member } | null;

interface Props {
  healthConsent: boolean;
  headingLevel?: 2 | 3;
  /** "secondary" where the page already has its own primary action (onboarding's Finish). */
  addVariant?: "primary" | "secondary";
}

/** Member cards with add / edit (dialog) and remove (confirmation). Used by Family and onboarding. */
export function FamilyManager({ healthConsent, headingLevel = 2, addVariant = "primary" }: Props) {
  const { t } = useTranslation();
  const members = useMembers();
  const remove = useDeleteMember();
  const [editing, setEditing] = useState<Editing>(null);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const headingRef = useRef<HTMLHeadingElement>(null);
  // Set when the element that opened a dialog disappears (removed card, empty-state button).
  const focusHeading = useRef(false);
  const Heading = headingLevel === 3 ? "h3" : "h2";
  const childLevel = headingLevel === 3 ? 4 : 3;
  // Links like "Edit Dad's details" on a plan page open that member's form straight away.
  const [params, setParams] = useSearchParams();
  const editId = params.get("edit");
  const [openedFor, setOpenedFor] = useState<string | null>(null);
  if (editId && editId !== openedFor && members.data) {
    // Adjusting state while rendering (React's pattern for state derived from the URL).
    setOpenedFor(editId);
    const member = members.data.find((m) => m.id === editId);
    if (member) setEditing({ mode: "edit", member });
  }
  useEffect(() => {
    if (!editId || openedFor !== editId) return;
    focusHeading.current = true; // the link that opened the form is on another page
    setParams(
      (current) => {
        current.delete("edit");
        return current;
      },
      { replace: true },
    );
  }, [editId, openedFor, setParams]);
  const returnFocus = () => {
    if (!focusHeading.current) return null;
    focusHeading.current = false;
    return headingRef.current;
  };

  if (members.isPending) {
    return (
      <div
        aria-hidden="true"
        className="h-56 rounded-md bg-surface-soft motion-safe:animate-pulse"
      />
    );
  }
  if (members.isError) {
    return <ErrorState error={members.error} onRetry={() => void members.refetch()} />;
  }

  const list = members.data;
  const full = list.length >= MAX_MEMBERS;
  const addButton = (
    <Button
      variant={addVariant}
      icon={<Plus aria-hidden="true" className="size-4" strokeWidth={2} />}
      onClick={() => setEditing({ mode: "add" })}
      disabled={full}
    >
      {t("family.add")}
    </Button>
  );

  const confirmRemove = () => {
    if (!removing) return;
    const name = removing.nickname;
    remove.mutate(removing.id, {
      onSuccess: () => {
        focusHeading.current = true;
        setRemoving(null);
        setAnnouncement(t("family.removed", { name }));
      },
    });
  };
  const removeError =
    remove.error instanceof ApiError ? remove.error.code : remove.error ? "generic" : null;

  return (
    <section aria-labelledby="family-members">
      <div className="flex flex-col gap-4 tablet:flex-row tablet:items-center tablet:justify-between">
        <Heading
          ref={headingRef}
          id="family-members"
          tabIndex={-1}
          className="text-display-sm text-ink focus:outline-none"
        >
          {t("family.countLabel", { count: list.length })}
        </Heading>
        {list.length ? addButton : null}
      </div>
      {full ? <p className="mt-2 text-body-sm text-muted">{t("family.limitReached")}</p> : null}

      <p className="sr-only" role="status">
        {announcement}
      </p>

      {list.length === 0 ? (
        <div className="mt-6">
          <EmptyState
            icon={Users}
            title={t("family.emptyTitle")}
            body={t("family.emptyBody")}
            action={addButton}
            headingLevel={childLevel}
          />
        </div>
      ) : (
        <ul className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-4 tablet:grid-cols-2 desktop:grid-cols-3">
          {list.map((member) => (
            <li key={member.id}>
              <MemberCard
                member={member}
                headingLevel={childLevel}
                onEdit={() => setEditing({ mode: "edit", member })}
                onRemove={() => {
                  remove.reset();
                  setRemoving(member);
                }}
              />
            </li>
          ))}
        </ul>
      )}

      <Dialog
        open={editing !== null}
        title={
          editing?.mode === "edit"
            ? t("memberForm.editTitle", { name: editing.member.nickname })
            : t("memberForm.addTitle")
        }
        onClose={() => setEditing(null)}
        returnFocus={returnFocus}
      >
        {editing ? (
          <MemberForm
            member={editing.mode === "edit" ? editing.member : null}
            healthConsent={healthConsent}
            onCancel={() => setEditing(null)}
            onSaved={(saved) => {
              // The first add replaces the empty-state button that opened the dialog.
              if (list.length === 0) focusHeading.current = true;
              setAnnouncement(
                t(editing.mode === "edit" ? "family.updated" : "family.added", {
                  name: saved.nickname,
                }),
              );
              setEditing(null);
            }}
          />
        ) : null}
      </Dialog>

      <Dialog
        open={removing !== null}
        title={t("family.removeTitle", { name: removing?.nickname ?? "" })}
        description={t("family.removeBody")}
        onClose={() => setRemoving(null)}
        returnFocus={returnFocus}
      >
        {removeError ? (
          <p role="alert" className="mb-4 text-body-sm text-error">
            {t(`errors.${removeError}`)}
          </p>
        ) : null}
        <ActionRow>
          <Button variant="danger" loading={remove.isPending} onClick={confirmRemove}>
            {t("family.removeConfirm")}
          </Button>
          <Button variant="secondary" data-autofocus onClick={() => setRemoving(null)}>
            {t("common.cancel")}
          </Button>
        </ActionRow>
      </Dialog>
    </section>
  );
}
