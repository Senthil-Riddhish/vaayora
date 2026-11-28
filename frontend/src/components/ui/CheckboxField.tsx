import { useId } from "react";

interface Props {
  label: string;
  hint?: string | null;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

/** A native checkbox with its label (44 px target) and an optional hint read with it. */
export function CheckboxField({ label, hint, checked, onChange }: Props) {
  const hintId = useId();
  return (
    <div className="flex flex-col gap-1">
      <label className="flex min-h-11 cursor-pointer items-start gap-3 text-body-md text-ink">
        <input
          type="checkbox"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          aria-describedby={hint ? hintId : undefined}
          className="mt-0.5 size-5 shrink-0 accent-ink"
        />
        <span>{label}</span>
      </label>
      {hint ? (
        <p id={hintId} className="ml-8 text-body-sm text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
