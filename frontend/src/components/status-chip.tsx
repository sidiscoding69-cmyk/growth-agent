import { cn } from "@/lib/utils";

const STYLES: Record<string, string> = {
  new: "bg-surface-muted text-ink-muted",
  drafted: "bg-brand-soft text-brand",
  approved: "bg-ok/15 text-ok",
  opened: "bg-brand-soft text-brand",
  posted: "bg-ok/20 text-ok",
  rejected: "bg-danger/10 text-danger",
  stale: "bg-surface-muted text-ink-faint",
  not_posted: "bg-danger/10 text-danger",
  needs_review: "bg-brand-soft text-brand",
  enabled: "bg-ok/15 text-ok",
  disabled: "bg-surface-muted text-ink-faint",
  ok: "bg-ok/15 text-ok",
  warning: "bg-brand-soft text-brand",
  error: "bg-danger/10 text-danger",
};

export function StatusChip({ value }: { value: string }) {
  return (
    <span className={cn("chip capitalize", STYLES[value] ?? "bg-surface-muted text-ink-muted")}>
      {value.replaceAll("_", " ")}
    </span>
  );
}
