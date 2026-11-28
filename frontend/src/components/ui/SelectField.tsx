import { ChevronDown } from "lucide-react";
import { useId, type Ref, type SelectHTMLAttributes } from "react";

interface Option<T extends string> {
  value: T;
  label: string;
}

interface Props<T extends string> extends Omit<
  SelectHTMLAttributes<HTMLSelectElement>,
  "id" | "value" | "onChange"
> {
  label: string;
  options: Option<T>[];
  value: T;
  onChange: (value: T) => void;
  ref?: Ref<HTMLSelectElement>;
}

/** A native select (keyboard, screen readers and phone pickers work as people expect), styled
 * like TextInput: 56px tall, label above, ink focus outline. */
export function SelectField<T extends string>({
  label,
  options,
  value,
  onChange,
  className = "",
  ref,
  ...rest
}: Props<T>) {
  const id = useId();
  return (
    <div className={`flex min-w-0 flex-col gap-2 ${className}`}>
      <label htmlFor={id} className="text-caption text-ink">
        {label}
      </label>
      <div className="relative">
        <select
          ref={ref}
          id={id}
          value={value}
          onChange={(event) => onChange(event.target.value as T)}
          className="h-14 w-full appearance-none rounded-sm border border-muted-soft bg-canvas pr-10 pl-3 text-body-md text-ink focus:outline-2 focus:-outline-offset-2 focus:outline-ink"
          {...rest}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-ink"
          strokeWidth={1.75}
        />
      </div>
    </div>
  );
}
