import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  body: string;
  action?: ReactNode;
}

export function EmptyState({ icon: Icon, title, body, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center rounded-md border border-hairline px-6 py-12 text-center tablet:px-12">
      <span className="flex size-14 items-center justify-center rounded-full bg-surface-strong">
        <Icon aria-hidden="true" className="size-6 text-ink" strokeWidth={1.75} />
      </span>
      <h2 className="mt-5 text-title-md text-ink">{title}</h2>
      <p className="mt-2 max-w-[52ch] text-body-sm text-muted">{body}</p>
      {action ? <div className="mt-6">{action}</div> : null}
    </div>
  );
}
