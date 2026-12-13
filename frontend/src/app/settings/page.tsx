"use client";

import { useEffect, useState } from "react";
import { ApiBanner } from "@/components/api-banner";
import { PageHeader } from "@/components/page-header";
import { StatCard } from "@/components/stat-card";
import { StatusChip } from "@/components/status-chip";
import { api } from "@/lib/api";
import { errorMessage, formatUsd } from "@/lib/utils";

type Obj = Record<string, unknown>;
type Check = { name: string; status: string; message: string };

const obj = (v: unknown): Obj => (v && typeof v === "object" ? (v as Obj) : {});

function Flag({ on, label }: { on: boolean; label: string }) {
  return <span className={`chip ${on ? "bg-ok/15 text-ok" : "bg-surface-muted text-ink-faint"}`}>{label}</span>;
}

export default function SettingsPage() {
  const [s, setS] = useState<Obj | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .settings()
      .then(setS)
      .catch((e) => setError(errorMessage(e)));
  }, []);

  const budgets = obj(s?.budgets);
  const schedule = obj(s?.schedule);
  const adapters = obj(s?.adapters);
  const reddit = obj(s?.reddit);
  const doctor = obj(s?.doctor);
  const checks = (Array.isArray(doctor.checks) ? doctor.checks : []) as Check[];
  const times = Array.isArray(schedule.times) ? (schedule.times as unknown[]).map(String) : [];

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" description="Read-only view of the running configuration, budgets and environment health." />
      {error ? <ApiBanner error={error} /> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Run budget" value={formatUsd(budgets.run_usd as number)} hint="Cloud quality cap" />
        <StatCard label="Daily budget" value={formatUsd(budgets.day_usd as number)} hint="Cloud quality cap" />
        <StatCard label="Monthly budget" value={formatUsd(budgets.month_usd as number)} hint="Cloud quality cap" />
        <StatCard
          label="Auto-post"
          value={s ? (s.auto_post_supported ? "On" : "Off") : "—"}
          hint={`Mode: ${String(s?.publishing_mode ?? "—")}`}
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel-pad space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Adapter flags</h2>
          <ul className="space-y-3">
            {Object.entries(adapters).map(([name, cfg]) => (
              <li key={name} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-medium">{name.replaceAll("_", " ")}</span>
                <span className="flex flex-wrap gap-1.5">
                  {Object.entries(obj(cfg)).map(([k, v]) => (
                    <Flag key={k} on={v === true} label={k.replaceAll("_", " ")} />
                  ))}
                </span>
              </li>
            ))}
            <li className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 text-sm">
              <span className="font-medium">reddit</span>
              <span className="flex flex-wrap gap-1.5">
                <Flag on={reddit.live_collection_enabled === true} label="live collection" />
                <Flag on={reddit.manual_url_intake_enabled === true} label="manual intake" />
              </span>
            </li>
          </ul>
          {typeof reddit.block_reason === "string" && reddit.block_reason ? (
            <p className="rounded-xl border border-line bg-surface-muted px-3 py-2 text-xs text-ink-muted">
              {reddit.block_reason}
            </p>
          ) : null}
        </section>

        <section className="panel-pad space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Runtime</h2>
          <dl className="grid grid-cols-[120px_1fr] gap-y-2 text-sm">
            <dt className="text-ink-faint">Version</dt>
            <dd>{String(s?.version ?? "—")}</dd>
            <dt className="text-ink-faint">Bind host</dt>
            <dd className="font-mono">{String(s?.bind_host ?? "—")}</dd>
            <dt className="text-ink-faint">In Docker</dt>
            <dd>{s ? (s.in_docker ? "yes" : "no") : "—"}</dd>
            <dt className="text-ink-faint">Schedule</dt>
            <dd>
              {schedule.enabled ? times.join(", ") || "enabled" : "disabled"}
              {schedule.timezone ? <span className="text-ink-faint"> ({String(schedule.timezone)})</span> : null}
            </dd>
          </dl>

          <h2 className="pt-2 text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Theme legend</h2>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl border border-[#edeff1] bg-white p-3 text-[#1a1a1b]">
              <div className="mb-2 h-2 w-full rounded-full bg-[#FF4500]" />
              Light · white + <span className="font-mono">#FF4500</span>
            </div>
            <div className="rounded-xl border border-[#1f261f] bg-[#0a0a0a] p-3 text-[#f2f7f2]">
              <div className="mb-2 h-2 w-full rounded-full bg-[#39FF14]" />
              Dark · black + <span className="font-mono">#39FF14</span>
            </div>
          </div>
        </section>
      </div>

      <section className="panel-pad space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Doctor</h2>
          {typeof doctor.overall === "string" ? <StatusChip value={doctor.overall} /> : null}
        </div>
        <ul className="divide-y divide-line">
          {checks.map((c) => (
            <li key={c.name} className="flex flex-wrap items-start justify-between gap-2 py-2 text-sm">
              <div>
                <div className="font-medium">{c.name.replaceAll("_", " ")}</div>
                <div className="text-xs text-ink-muted">{c.message}</div>
              </div>
              <StatusChip value={c.status} />
            </li>
          ))}
        </ul>
        <details className="rounded-xl border border-line bg-surface-muted p-3">
          <summary className="cursor-pointer text-xs font-medium text-ink-muted">Raw doctor JSON</summary>
          <pre className="mt-2 max-h-80 overflow-auto font-mono text-xs">{JSON.stringify(doctor, null, 2)}</pre>
        </details>
      </section>
    </div>
  );
}
