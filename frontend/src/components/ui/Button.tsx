import type { ButtonHTMLAttributes, MouseEvent, ReactNode } from "react";
import { Link, type LinkProps } from "react-router";

type Variant = "primary" | "secondary" | "tertiary" | "danger" | "dangerText";
type Size = "md" | "sm";

const BASE =
  "inline-flex items-center justify-center gap-2 rounded-sm transition-colors duration-150 disabled:cursor-not-allowed aria-busy:cursor-progress";

const VARIANTS: Record<Variant, string> = {
  // design: button-primary / -active / -disabled
  primary:
    "bg-primary-active text-on-primary hover:bg-primary-pressed active:bg-primary-pressed disabled:bg-primary-disabled disabled:active:bg-primary-disabled",
  // design: button-secondary (white fill, 1px ink outline)
  secondary:
    "bg-canvas text-ink border border-ink hover:bg-surface-soft disabled:border-border-strong disabled:text-muted",
  // design: button-tertiary-text (underlined on hover)
  tertiary: "bg-transparent text-ink underline-offset-4 hover:underline disabled:text-muted",
  // Destructive confirmations (delete / remove): error red, never the brand colour.
  danger: "bg-error text-on-primary hover:bg-error-hover active:bg-error-hover disabled:opacity-60",
  dangerText: "bg-transparent text-error underline-offset-4 hover:underline disabled:text-muted",
};

const SIZES: Record<Size, string> = {
  md: "h-12 whitespace-nowrap text-button-md",
  sm: "h-11 whitespace-nowrap text-button-sm",
};

/** `wrap`: long labels may break onto two lines on small screens (height grows, ≥ 44 px). */
const WRAP_SIZES: Record<Size, string> = {
  md: "min-h-12 py-2 text-center text-button-md",
  sm: "min-h-11 py-2 text-center text-button-sm",
};

const PADDING: Record<Variant, Record<Size, string>> = {
  primary: { md: "px-6", sm: "px-5" },
  secondary: { md: "px-6", sm: "px-5" },
  tertiary: { md: "px-2", sm: "px-2" },
  danger: { md: "px-6", sm: "px-5" },
  dangerText: { md: "px-2", sm: "px-2" },
};

export function buttonClasses(
  variant: Variant = "primary",
  size: Size = "md",
  extra = "",
  wrap = false,
): string {
  const sizing = wrap ? WRAP_SIZES[size] : SIZES[size];
  return [BASE, VARIANTS[variant], sizing, PADDING[variant][size], extra].filter(Boolean).join(" ");
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  loadingLabel?: string;
  icon?: ReactNode;
  fullWidth?: boolean;
}

/**
 * While `loading`, the button stays focusable (aria-disabled, not native `disabled`) so keyboard
 * focus is not lost, keeps its normal colours so the label stays readable, and ignores clicks
 * (including form submission).
 */
export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  loadingLabel,
  icon,
  fullWidth = false,
  className = "",
  children,
  disabled,
  onClick,
  type = "button",
  ...rest
}: ButtonProps) {
  const inactive = loading || Boolean(disabled);
  const handleClick = (event: MouseEvent<HTMLButtonElement>) => {
    if (inactive) {
      event.preventDefault();
      return;
    }
    onClick?.(event);
  };

  return (
    <button
      type={type}
      className={buttonClasses(variant, size, `${fullWidth ? "w-full" : ""} ${className}`)}
      disabled={disabled && !loading ? true : undefined}
      aria-disabled={inactive || undefined}
      aria-busy={loading || undefined}
      onClick={handleClick}
      {...rest}
    >
      {loading ? <Spinner /> : icon}
      <span>{loading && loadingLabel ? loadingLabel : children}</span>
    </button>
  );
}

interface ButtonLinkProps extends LinkProps {
  variant?: Variant;
  size?: Size;
  icon?: ReactNode;
  /** Allow a long label to wrap onto two lines on small screens. */
  wrap?: boolean;
}

export function ButtonLink({
  variant = "primary",
  size = "md",
  icon,
  wrap = false,
  className = "",
  children,
  ...rest
}: ButtonLinkProps) {
  return (
    <Link className={buttonClasses(variant, size, className, wrap)} {...rest}>
      <span>{children}</span>
      {icon}
    </Link>
  );
}

function Spinner() {
  return (
    <span
      aria-hidden="true"
      className="size-4 rounded-full border-2 border-current border-t-transparent motion-safe:animate-spin"
    />
  );
}
