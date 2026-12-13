"use client";

import { useEffect, useState } from "react";
import { ApiBanner } from "@/components/api-banner";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { StatusChip } from "@/components/status-chip";
import { api } from "@/lib/api";
import { errorMessage, formatWhen } from "@/lib/utils";

type Runs = Awaited<ReturnType<typeof api.runs>>["runs"];
type Events = Awaited<ReturnType<typeof api.audit>>["events"];

export default function HistoryPage() {
  const [runs, setRuns] = useState<Runs | null>(null);
  const [events, setEvents] = useState<Events | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.runs(), api.audit()])
      .then(([r, a]) => {
        setRuns(r.runs);
        setEvents(a.events);
      })
      .catch((e) => setError(errorMessage(e)));
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader title="History" description="Batch runs and the audit trail of every operator action." />
      {error ? <ApiBanner error={error} /> : null}

      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Batch runs</h2>
        {runs && runs.length === 0 ? (
          <EmptyState title="No runs yet" body="Batches appear here after the scheduler or CLI runs one." />
        ) : (
          <div className="panel overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-ink-faint">
                  <th className="px-4 py-3 font-medium">Batch</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Started</th>
                  <th className="px-4 py-3 font-medium">Ended</th>
                  <th className="px-4 py-3 font-medium">Adapters</th>
                  <th className="px-4 py-3 font-medium">Warnings</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {(runs ?? []).map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3 font-medium capitalize">
                      {r.batch_name}
                      {r.dry_run ? <span className="chip ml-2 bg-surface-muted text-ink-muted">dry run</span> : null}
                    </td>
                    <td className="px-4 py-3">
                      <StatusChip value={r.status} />
                    </td>
                    <td className="px-4 py-3 text-ink-muted">{formatWhen(r.started_at)}</td>
                    <td className="px-4 py-3 text-ink-muted">{formatWhen(r.ended_at)}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(r.adapter_statuses ?? {}).map(([k, v]) => (
                          <span key={k} className="chip bg-surface-muted text-ink-muted">
                            {k}: {typeof v === "string" ? v : JSON.stringify(v)}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-ink-muted">{r.warnings?.length ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Audit events</h2>
        {events && events.length === 0 ? (
          <EmptyState title="No audit events" body="Approvals, Open & Copy, and outcomes are logged here." />
        ) : (
          <div className="panel overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-ink-faint">
                  <th className="px-4 py-3 font-medium">When</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                  <th className="px-4 py-3 font-medium">Object</th>
                  <th className="px-4 py-3 font-medium">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {(events ?? []).map((ev) => (
                  <tr key={ev.id}>
                    <td className="whitespace-nowrap px-4 py-3 text-ink-muted">{formatWhen(ev.created_at)}</td>
                    <td className="px-4 py-3 font-medium">{ev.action.replaceAll("_", " ")}</td>
                    <td className="px-4 py-3 text-ink-muted">
                      {ev.object_type ?? "—"}
                      {ev.object_id ? <span className="ml-1 font-mono text-xs">{ev.object_id.slice(0, 8)}</span> : null}
                    </td>
                    <td className="px-4 py-3">{ev.result ? <StatusChip value={ev.result} /> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
