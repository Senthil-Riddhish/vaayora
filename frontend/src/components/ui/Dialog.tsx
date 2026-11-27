import { X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

interface DialogProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Short description read with the title (e.g. what a confirmation will do). */
  description?: string;
  /**
   * Where focus goes after closing when the opener is gone (e.g. a removed card).
   * Returning null falls back to the element that opened the dialog.
   */
  returnFocus?: () => HTMLElement | null;
}

/**
 * design: modal over a 50 % scrim. Uses the native <dialog> (showModal) so the browser handles
 * focus trapping, Escape and the inert background.
 * Initial focus: the first element marked `data-autofocus` (e.g. the first field, or Cancel in
 * a destructive confirmation), else the close button. On close, focus returns to the opener.
 */
export function Dialog({ open, title, onClose, children, description, returnFocus }: DialogProps) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const returnFocusRef = useRef(returnFocus);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    returnFocusRef.current = returnFocus;
  });

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      opener.current = document.activeElement as HTMLElement | null;
      dialog.showModal();
      dialog.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    } else if (!open && dialog.open) {
      dialog.close(); // first leave modal mode, then the page is focusable again
      const target = returnFocusRef.current?.() ?? opener.current;
      if (target?.isConnected) target.focus();
      opener.current = null;
    }
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-xl overflow-y-auto rounded-md bg-canvas p-0 text-ink shadow-float backdrop:bg-scrim/50"
    >
      {open ? (
        <div className="p-6 tablet:p-8">
          <div className="flex items-start justify-between gap-4">
            <h2 id={titleId} className="text-display-sm text-ink">
              {title}
            </h2>
            <button
              type="button"
              onClick={onClose}
              aria-label={t("common.close")}
              className="-m-2 flex size-11 shrink-0 items-center justify-center rounded-full hover:bg-surface-soft"
            >
              <X aria-hidden="true" className="size-5" strokeWidth={1.75} />
            </button>
          </div>
          {description ? (
            <p id={descId} className="mt-2 text-body-md text-body">
              {description}
            </p>
          ) : null}
          <div className="mt-6">{children}</div>
        </div>
      ) : null}
    </dialog>
  );
}

/** Action row for dialogs and steps: primary first in the DOM (and tab order), shown on the
 * right from tablet up and on top on phones. */
export function ActionRow({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-col gap-3 tablet:flex-row-reverse tablet:justify-start">
      {children}
    </div>
  );
}
