import { CircleAlert } from "lucide-react";
import { useId, type InputHTMLAttributes, type Ref } from "react";

interface TextInputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: string;
  hint?: string;
  error?: string | null;
  ref?: Ref<HTMLInputElement>;
}

/**
 * design: text-input — 56px, 8px radius, label above, 2px ink border on focus (no glow).
 * Resting border uses `muted-soft` (≈3.1:1 on white) instead of the design's #c1c1c1 so the
 * field edge meets WCAG 1.4.11 (accessibility wins over the design file).
 * The focus border is drawn as an inset 2px outline so the text does not shift.
 */
export function TextInput({ label, hint, error, className = "", ref, ...rest }: TextInputProps) {
  const id = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const showHint = Boolean(hint) && !error;
  const describedBy = [showHint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ");

  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <label htmlFor={id} className="text-caption text-ink">
        {label}
      </label>
      <input
        ref={ref}
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={[
          "h-14 w-full rounded-sm border bg-canvas px-3 text-body-md text-ink",
          "placeholder:text-muted",
          "focus:outline-2 focus:-outline-offset-2",
          error ? "border-error focus:outline-error" : "border-muted-soft focus:outline-ink",
        ].join(" ")}
        {...rest}
      />
      {showHint ? (
        <p id={hintId} className="text-body-sm text-muted">
          {hint}
        </p>
      ) : null}
      {/* Always present, so an error is announced even when focus is already in the field. */}
      <div aria-live="polite">
        {error ? (
          <p id={errorId} className="flex items-start gap-1.5 text-body-sm text-error">
            <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span>{error}</span>
          </p>
        ) : null}
      </div>
    </div>
  );
}
