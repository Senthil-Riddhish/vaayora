import { Check } from "lucide-react";
import { useId } from "react";

interface Option<T extends string> {
  value: T;
  label: string;
}

interface BaseProps<T extends string> {
  legend: string;
  hint?: string;
  options: Option<T>[];
  disabled?: boolean;
}

interface SingleProps<T extends string> extends BaseProps<T> {
  multiple?: false;
  value: T;
  onChange: (value: T) => void;
}

interface MultiProps<T extends string> extends BaseProps<T> {
  multiple: true;
  value: T[];
  onChange: (value: T[]) => void;
}

/**
 * design: pill chips. Real radio / checkbox inputs inside a fieldset, so keyboard and screen
 * readers work natively (arrow keys for radios, Space for checkboxes).
 */
export function ChoiceChips<T extends string>(props: SingleProps<T> | MultiProps<T>) {
  const { legend, hint, options, disabled = false } = props;
  const name = useId();
  const hintId = `${name}-hint`;
  const isChecked = (value: T) =>
    props.multiple ? props.value.includes(value) : props.value === value;
  const toggle = (value: T) => {
    if (props.multiple) {
      props.onChange(
        props.value.includes(value)
          ? props.value.filter((v) => v !== value)
          : [...props.value, value],
      );
    } else {
      props.onChange(value);
    }
  };

  return (
    <fieldset disabled={disabled} aria-describedby={hint ? hintId : undefined}>
      <legend className="text-caption text-ink">{legend}</legend>
      {hint ? (
        <p id={hintId} className="mt-1 text-body-sm text-muted">
          {hint}
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap gap-2">
        {options.map((option) => {
          const checked = isChecked(option.value);
          return (
            <label
              key={option.value}
              className={`relative inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-full border px-4 text-button-sm transition-colors duration-150 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ink has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-60 ${
                checked
                  ? "border-ink bg-ink text-canvas"
                  : "border-muted-soft bg-canvas text-ink hover:border-ink"
              }`}
            >
              <input
                type={props.multiple ? "checkbox" : "radio"}
                name={name}
                value={option.value}
                checked={checked}
                onChange={() => toggle(option.value)}
                className="sr-only"
              />
              {checked ? <Check aria-hidden="true" className="size-4" strokeWidth={2} /> : null}
              {option.label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
