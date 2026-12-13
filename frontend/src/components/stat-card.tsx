import type { ReactNode } from "react";

export function StatCard({
  label,
  value,
  hint,
  icon,
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  icon?: ReactNode;
}) {
  return (
    <div className="panel-pad relative overflow-hidden">
      <div className="absolute -right-6 -top-6 h-24 w-24 rounded-full bg-brand-soft blur-2xl" />
      <div className="relative flex items-start justify-between gap-3">
        <div>
          <div className="text-xs font-medium uppercase tracking-[0.08em] text-ink-faint">{label}</div>
          <div className="mt-2 font-display text-3xl font-semibold tracking-tight">{value}</div>
          {hint ? <div className="mt-1 text-xs text-ink-muted">{hint}</div> : null}
        </div>
        {icon ? <div className="rounded-xl bg-brand-soft p-2 text-brand">{icon}</div> : null}
      </div>
    </div>
  );
}
