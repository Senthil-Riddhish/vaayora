import { useId } from "react";

interface Props {
  label: string;
  checked: boolean;
  busy?: boolean;
  describedBy?: string;
  onChange: (checked: boolean) => void;
}

/** An on/off switch (role="switch") with its visible label, 44 px tall row. */
export function Switch({ label, checked, busy = false, describedBy, onChange }: Props) {
  const labelId = useId();
  const toggle = () => {
    if (!busy) onChange(!checked);
  };
  return (
    // A <label> round both: clicking the words flips the switch too.
    <label className="flex min-h-11 cursor-pointer items-center gap-4">
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={labelId}
        aria-describedby={describedBy}
        aria-busy={busy || undefined}
        onClick={toggle}
        className="inline-flex h-11 w-14 shrink-0 items-center"
      >
        <span
          aria-hidden="true"
          className={`relative inline-flex h-8 w-14 items-center rounded-full border-2 transition-colors duration-150 motion-reduce:transition-none ${
            checked ? "border-ink bg-ink" : "border-muted-soft bg-canvas"
          }`}
        >
          <span
            className={`size-5 rounded-full transition-transform duration-150 motion-reduce:transition-none ${
              checked ? "translate-x-7 bg-canvas" : "translate-x-1 bg-muted-soft"
            }`}
          />
        </span>
      </button>
      <span id={labelId} className="text-body-md text-ink">
        {label}
      </span>
    </label>
  );
}
