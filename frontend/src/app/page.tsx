"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, ClipboardList, Cloud, Cpu, Users } from "lucide-react";
import { ApiBanner } from "@/components/api-banner";
import { PageHeader } from "@/components/page-header";
import { StatCard } from "@/components/stat-card";
import { StatusChip } from "@/components/status-chip";
import { api, type TodayOverview } from "@/lib/api";
import { formatUsd, formatWhen } from "@/lib/utils";

export default function TodayPage() {
  const [data, setData] = useState<TodayOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .today()
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);

  return (
    <div>
      <PageHeader
        title="Today"
        description="Batch health, review funnel, model spend and adapter status — Open & Copy only."
        actions={
          <Link href="/review" className="btn-primary">
            Open review queue
          </Link>
        }
      />
      {error ? <ApiBanner error={error} /> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Awaiting review"
          value={data?.funnel.awaiting_review ?? "—"}
          hint="New / drafted / needs review"
          icon={<ClipboardList className="h-4 w-4" />}
        />
        <StatCard
          label="Approved"
          value={data?.funnel.approved ?? "—"}
          hint="Ready for Open & Copy"
          icon={<CheckCircle2 className="h-4 w-4" />}
        />
        <StatCard
          label="Opened / Posted"
          value={`${data?.funnel.opened ?? "—"} / ${data?.funnel.posted ?? "—"}`}
          hint="Manual outcomes"
        />
        <StatCard
          label="Identities enabled"
          value={`${data?.identities.enabled ?? "—"} / ${data?.identities.total ?? 4}`}
          hint="Consent + Chrome profile"
          icon={<Users className="h-4 w-4" />}
        />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <div className="panel-pad lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Last batch</h2>
            {data?.last_run ? <StatusChip value={data.last_run.status} /> : null}
          </div>
          {data?.last_run ? (
            <div className="space-y-3 text-sm">
              <div className="flex flex-wrap gap-x-6 gap-y-2">
                <div>
                  <span className="text-ink-faint">Batch</span>{" "}
                  <span className="font-medium capitalize">{data.last_run.batch_name}</span>
                </div>
                <div>
                  <span className="text-ink-faint">Started</span> {formatWhen(data.last_run.started_at)}
                </div>
                <div>
                  <span className="text-ink-faint">Dry run</span> {data.last_run.dry_run ? "yes" : "no"}
                </div>
              </div>
              <div>
                <div className="mb-2 text-ink-faint">Adapters</div>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(data.last_run.adapter_statuses || {}).map(([name, status]) => (
                    <span key={name} className="chip bg-surface-muted text-ink-muted">
                      {name}: {typeof status === "string" ? status : JSON.stringify(status)}
                    </span>
                  ))}
                  {!Object.keys(data.last_run.adapter_statuses || {}).length ? (
                    <span className="text-ink-faint">No adapter statuses recorded</span>
                  ) : null}
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm text-ink-muted">No batch runs yet. Run a dry batch from the CLI.</p>
          )}
        </div>

        <div className="panel-pad space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Cloud spend</h2>
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-brand-soft p-2 text-brand">
              <Cloud className="h-4 w-4" />
            </div>
            <div>
              <div className="text-2xl font-semibold">{formatUsd(data?.spend.day_actual_usd)}</div>
              <div className="text-xs text-ink-muted">
                of {formatUsd(data?.spend.limits.day)} daily / {formatUsd(data?.spend.limits.month)} monthly
              </div>
            </div>
          </div>
          <div className="rounded-xl border border-line bg-surface-muted px-3 py-2 text-xs text-ink-muted">
            Month actual: {formatUsd(data?.spend.month_actual_usd)}. Run cap{" "}
            {formatUsd(data?.spend.limits.run)}. Auto-post:{" "}
            <span className="font-medium text-brand">
              {data?.auto_post_supported ? "enabled (unexpected)" : "disabled"}
            </span>
          </div>
        </div>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="panel-pad">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">
            By platform
          </h2>
          <div className="space-y-2">
            {Object.entries(data?.funnel.by_platform || {}).map(([platform, count]) => (
              <div key={platform} className="flex items-center justify-between text-sm">
                <span className="capitalize text-ink-muted">{platform}</span>
                <span className="font-medium">{count}</span>
              </div>
            ))}
            {!Object.keys(data?.funnel.by_platform || {}).length ? (
              <p className="text-sm text-ink-faint">No opportunities yet</p>
            ) : null}
          </div>
        </div>
        <div className="panel-pad">
          <div className="mb-3 flex items-center gap-2">
            <Cpu className="h-4 w-4 text-brand" />
            <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">
              Trend brief
            </h2>
          </div>
          {data?.trend_brief ? (
            <div className="text-sm">
              <div className="text-ink-muted">Date {data.trend_brief.brief_date}</div>
              <div className="mt-1 font-medium">{data.trend_brief.topic_count} topics</div>
              <Link href="/trends" className="mt-3 inline-flex text-sm text-brand hover:underline">
                View trends →
              </Link>
            </div>
          ) : (
            <p className="text-sm text-ink-muted">Morning Last30Days brief not created yet.</p>
          )}
        </div>
      </div>
    </div>
  );
}
