"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CalendarX, ExternalLink } from "lucide-react";
import { ApiBanner } from "@/components/api-banner";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { api } from "@/lib/api";
import { errorMessage, formatWhen } from "@/lib/utils";

type Trends = Awaited<ReturnType<typeof api.trends>>;
type Row = Record<string, unknown>;

const STALE_DAYS = 30;
const str = (v: unknown) => (typeof v === "string" && v ? v : null);

function ageDays(iso: string | null): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? null : (Date.now() - t) / 86_400_000;
}

export default function TrendsPage() {
  const [data, setData] = useState<Trends | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .trends()
      .then(setData)
      .catch((e) => setError(errorMessage(e)));
  }, []);

  const topics = (data?.topics ?? []) as Row[];
  const evidence = (data?.evidence ?? []) as Row[];
  const undated = evidence.filter((e) => ageDays(str(e.date)) === null).length;
  const stale = evidence.filter((e) => (ageDays(str(e.date)) ?? 0) > STALE_DAYS).length;

  return (
    <div className="space-y-6">
      <PageHeader title="Trends" description="Morning brief from the Last30Days research pass: what's spiking and the evidence behind it." />
      {error ? <ApiBanner error={error} /> : null}

      {data && !data.brief ? (
        <EmptyState title="No trend brief yet" body="Run a morning batch to generate the Last30Days brief." />
      ) : null}

      {data?.brief ? (
        <section className="panel-pad space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Morning brief</h2>
            <span className="chip bg-brand-soft text-brand">{data.brief.brief_date}</span>
          </div>
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink-muted">
            {data.brief.research_brief || "No narrative brief was recorded for this date."}
          </p>
        </section>
      ) : null}

      {undated + stale > 0 ? (
        <div className="flex items-start gap-3 rounded-2xl border border-brand/30 bg-brand-soft px-4 py-3 text-sm">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-brand" />
          <div>
            <div className="font-medium text-brand">Check freshness before acting</div>
            <div className="text-ink-muted">
              {stale ? `${stale} evidence item(s) are older than ${STALE_DAYS} days. ` : ""}
              {undated ? `${undated} item(s) have no date and can't be verified as recent.` : ""}
            </div>
          </div>
        </div>
      ) : null}

      {topics.length ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Topics</h2>
          <div className="grid gap-4 md:grid-cols-2">
            {topics.map((t, i) => {
              const sources = Array.isArray(t.sources) ? (t.sources as unknown[]).map(String) : [];
              return (
                <article key={i} className="panel-pad space-y-2">
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="font-semibold">
                      <span className="mr-2 text-ink-faint">#{String(t.rank ?? i + 1)}</span>
                      {str(t.topic) ?? "Untitled topic"}
                    </h3>
                    {typeof t.velocity_score === "number" ? (
                      <span className="chip bg-surface-muted text-ink-muted">velocity {t.velocity_score.toFixed(2)}</span>
                    ) : null}
                  </div>
                  {str(t.why_spiking) ? <p className="text-sm text-ink-muted">{str(t.why_spiking)}</p> : null}
                  <div className="flex flex-wrap gap-2">
                    {str(t.momentum) ? <span className="chip bg-brand-soft text-brand">{str(t.momentum)}</span> : null}
                    {sources.map((s) => (
                      <span key={s} className="chip bg-surface-muted text-ink-muted">
                        {s}
                      </span>
                    ))}
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      ) : null}

      {evidence.length ? (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Evidence</h2>
          <ul className="panel divide-y divide-line">
            {evidence.map((e, i) => {
              const date = str(e.date);
              const age = ageDays(date);
              const url = str(e.url);
              return (
                <li key={i} className="flex flex-wrap items-start justify-between gap-3 px-5 py-3">
                  <div className="min-w-0 space-y-1">
                    <div className="text-sm font-medium">{str(e.topic) ?? "—"}</div>
                    {str(e.why) ? <div className="text-xs text-ink-muted">{str(e.why)}</div> : null}
                    {url ? (
                      <a
                        href={url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="inline-flex max-w-full items-center gap-1 truncate text-xs text-brand hover:underline"
                      >
                        <span className="truncate">{url}</span> <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    {age === null ? (
                      <span className="chip bg-danger/10 text-danger">
                        <CalendarX className="mr-1 h-3 w-3" /> Undated
                      </span>
                    ) : (
                      <>
                        {age > STALE_DAYS ? <span className="chip bg-surface-muted text-ink-faint">Stale</span> : null}
                        <span className="text-ink-faint">{formatWhen(date)}</span>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
