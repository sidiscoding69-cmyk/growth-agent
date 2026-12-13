"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpenText,
  ClipboardList,
  FlaskConical,
  History,
  LayoutDashboard,
  MessageSquareQuote,
  Radar,
  Settings,
  Sparkles,
  TrendingUp,
  Users,
  Waypoints,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "./theme-toggle";

const NAV = [
  { href: "/", label: "Today", icon: LayoutDashboard },
  { href: "/review", label: "Review Queue", icon: ClipboardList },
  { href: "/accounts", label: "Accounts", icon: Users },
  { href: "/campaigns", label: "Campaigns", icon: Waypoints },
  { href: "/prompt-studio", label: "Prompt Studio", icon: FlaskConical },
  { href: "/reddit-discovery", label: "Reddit discovery", icon: Radar },
  { href: "/trends", label: "Trends", icon: TrendingUp },
  { href: "/communities", label: "Communities", icon: BookOpenText },
  { href: "/intake", label: "Manual Intake", icon: MessageSquareQuote },
  { href: "/history", label: "History", icon: History },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="flex h-full w-[248px] shrink-0 flex-col border-r border-line bg-surface-raised/80 backdrop-blur">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-brand text-brand-fg shadow-[0_0_24px_var(--glow)]">
          <Sparkles className="h-5 w-5" />
        </div>
        <div>
          <div className="font-display text-sm font-semibold tracking-tight">Oldo Growth</div>
          <div className="text-xs text-ink-faint">Open &amp; Copy only</div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 pb-4">
        {NAV.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition",
                active
                  ? "bg-brand-soft text-brand"
                  : "text-ink-muted hover:bg-surface-muted hover:text-ink",
              )}
            >
              <Icon className={cn("h-4 w-4", active ? "text-brand" : "text-ink-faint group-hover:text-ink")} />
              <span className="font-medium">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-line p-4">
        <div className="mb-3 rounded-xl border border-line bg-surface-muted px-3 py-2 text-[11px] leading-relaxed text-ink-muted">
          Auto-post is permanently disabled. Approve → Open &amp; Copy → post manually → Mark Posted.
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs text-ink-faint">Theme</span>
          <ThemeToggle />
        </div>
      </div>
    </aside>
  );
}
