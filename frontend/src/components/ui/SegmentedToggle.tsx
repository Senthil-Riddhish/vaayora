import type { ReactNode } from "react";

interface Option<T extends string> {
  value: T;
  label: string;
  icon?: ReactNode;
}

/** design: pill segmented control. Toggle buttons with aria-pressed, 44 px targets. */
export function SegmentedToggle<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: Option<T>[];
  onChange: (value: T) => void;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="inline-flex rounded-full border border-hairline p-0.5"
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={value === option.value}
          onClick={() => onChange(option.value)}
          className={[
            "inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-button-sm transition-colors duration-150 motion-reduce:transition-none",
            value === option.value ? "bg-ink text-canvas" : "text-muted hover:text-ink",
          ].join(" ")}
        >
          {option.icon}
          {option.label}
        </button>
      ))}
    </div>
  );
}
