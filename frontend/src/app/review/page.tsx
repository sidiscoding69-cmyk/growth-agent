"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, ClipboardCopy, ExternalLink, Save, Send, X } from "lucide-react";
import { ApiBanner } from "@/components/api-banner";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { StatusChip } from "@/components/status-chip";
import { api, type Identity, type Opportunity } from "@/lib/api";
import { errorMessage, formatWhen } from "@/lib/utils";

type Notice = { kind: "ok" | "err"; text: string };

const SCORES: [string, keyof Opportunity][] = [
  ["Overall", "overall_score"],
  ["Relevance", "relevance_score"],
  ["Conversation", "conversation_score"],
  ["Engagement", "engagement_quality_score"],
  ["Promotion", "promotion_suitability_score"],
];

function score(n: unknown) {
  return typeof n === "number" ? n.toFixed(2) : "—";
}

export default function ReviewPage() {
  const [opps, setOpps] = useState<Opportunity[]>([]);
  const [identities, setIdentities] = useState<Identity[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [notices, setNotices] = useState<Record<string, Notice>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    try {
      const [o, i] = await Promise.all([api.opportunities(), api.identities()]);
      setOpps(o.opportunities);
      setIdentities(i.identities);
      setError(null);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const usableFirst = useMemo(() => identities.find((i) => i.usable)?.id ?? "", [identities]);

  const draftOf = (o: Opportunity) => drafts[o.id] ?? o.draft_text ?? "";
  const identityOf = (o: Opportunity) => picked[o.id] ?? o.assigned_team_identity_id ?? usableFirst;

  const run = async (o: Opportunity, label: string, fn: () => Promise<string | void>) => {
    setBusy(`${o.id}:${label}`);
    try {
      const msg = await fn();
      setNotices((n) => ({ ...n, [o.id]: { kind: "ok", text: msg || `${label} done` } }));
      setDrafts((d) => {
        const next = { ...d };
        delete next[o.id];
        return next;
      });
      await load();
    } catch (e) {
      setNotices((n) => ({ ...n, [o.id]: { kind: "err", text: errorMessage(e) } }));
    } finally {
      setBusy(null);
    }
  };

  const save = (o: Opportunity) =>
    api.updateOpportunity(o.id, {
      draft_text: draftOf(o),
      assigned_team_identity_id: identityOf(o) || undefined,
    });

  return (
    <div>
      <PageHeader
        title="Review Queue"
        description="Edit, approve, then Open & Copy. Posting is always manual — nothing is submitted for you."
        actions={
          <button className="btn-secondary" onClick={() => void load()}>
            Refresh
          </button>
        }
      />
      {error ? <ApiBanner error={error} /> : null}

      {loaded && !error && opps.length === 0 ? (
        <EmptyState title="Queue is empty" body="Run a batch or add a URL via Manual Intake to see opportunities here." />
      ) : null}

      <div className="space-y-5">
        {opps.map((o) => {
          const identityId = identityOf(o);
          const identity = identities.find((i) => i.id === identityId);
          const dirty = draftOf(o) !== (o.draft_text ?? "");
          const status = o.review_status;
          const approved = status === "approved";
          const opened = status === "opened";
          // Approve only from draft-like states — not again after approve/open/post.
          const canApprove =
            ["new", "drafted", "needs_review"].includes(status) && !!draftOf(o).trim();
          const canOpen =
            (approved || opened) && !dirty && !!identity?.usable && !!identityId;
          const canMark = opened || approved;
          const notice = notices[o.id];
          const isBusy = busy?.startsWith(o.id) ?? false;
          const closed = ["posted", "rejected", "stale", "not_posted"].includes(status);

          return (
            <article key={o.id} className="panel-pad space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="chip bg-brand-soft capitalize text-brand">{o.platform}</span>
                    <span className="chip bg-surface-muted text-ink-muted">{o.source_adapter}</span>
                    <StatusChip value={o.review_status} />
                    {o.disclosure_required ? (
                      <span className="chip bg-brand-soft text-brand">Disclosure required</span>
                    ) : (
                      <span className="chip bg-surface-muted text-ink-faint">No disclosure</span>
                    )}
                    <span
                      className={`chip ${
                        o.promotion_allowed === "allowed"
                          ? "bg-ok/15 text-ok"
                          : o.promotion_allowed === "prohibited"
                            ? "bg-danger/10 text-danger"
                            : "bg-surface-muted text-ink-muted"
                      }`}
                    >
                      Promotion: {o.promotion_allowed}
                    </span>
                  </div>
                  <h2 className="text-base font-semibold text-ink">{o.title || "Untitled opportunity"}</h2>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-muted">
                    {o.community_name ? <span>{o.community_name}</span> : null}
                    <span>Discovered {formatWhen(o.discovered_at)}</span>
                    {o.published_at ? <span>Published {formatWhen(o.published_at)}</span> : null}
                    <a
                      href={o.source_url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1 text-brand hover:underline"
                    >
                      Source <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
                <div className="grid grid-cols-5 gap-2 text-center">
                  {SCORES.map(([label, key]) => (
                    <div key={key} className="rounded-xl border border-line bg-surface-muted px-2.5 py-1.5">
                      <div className="text-[10px] uppercase tracking-wide text-ink-faint">{label}</div>
                      <div className="text-sm font-semibold">{score(o[key])}</div>
                    </div>
                  ))}
                </div>
              </div>

              {o.content_excerpt ? (
                <blockquote className="rounded-xl border-l-2 border-brand bg-surface-muted px-4 py-3 text-sm text-ink-muted">
                  {o.content_excerpt}
                </blockquote>
              ) : null}
              {o.reason_selected ? (
                <p className="text-xs text-ink-faint">Why selected: {o.reason_selected}</p>
              ) : null}

              <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
                <div>
                  <label className="label" htmlFor={`draft-${o.id}`}>
                    Draft {dirty ? <span className="text-brand">· unsaved</span> : null}
                  </label>
                  <textarea
                    id={`draft-${o.id}`}
                    className="field min-h-[140px] resize-y"
                    value={draftOf(o)}
                    disabled={closed}
                    onChange={(e) => setDrafts((d) => ({ ...d, [o.id]: e.target.value }))}
                  />
                </div>
                <div className="space-y-3">
                  <div>
                    <label className="label" htmlFor={`id-${o.id}`}>
                      Identity
                    </label>
                    <select
                      id={`id-${o.id}`}
                      className="field"
                      value={identityId}
                      disabled={closed}
                      onChange={(e) => setPicked((p) => ({ ...p, [o.id]: e.target.value }))}
                    >
                      <option value="">Select identity…</option>
                      {identities.map((i) => (
                        <option key={i.id} value={i.id}>
                          {i.label}
                          {i.usable ? "" : " (not usable)"}
                        </option>
                      ))}
                    </select>
                    {identity && !identity.usable ? (
                      <p className="mt-1.5 text-xs text-danger">{identity.usable_reason}</p>
                    ) : null}
                  </div>
                  {o.engagement ? (
                    <div className="rounded-xl border border-line bg-surface-muted px-3 py-2 text-xs text-ink-muted">
                      <div>
                        Engagement: <span className="font-medium">{o.engagement.posted_status}</span>
                      </div>
                      {o.engagement.opened_at ? <div>Opened {formatWhen(o.engagement.opened_at)}</div> : null}
                      {o.engagement.posted_at ? <div>Posted {formatWhen(o.engagement.posted_at)}</div> : null}
                      {o.engagement.not_posted_reason ? <div>Reason: {o.engagement.not_posted_reason}</div> : null}
                    </div>
                  ) : null}
                </div>
              </div>

              {notice ? (
                <div
                  className={`rounded-xl border px-3 py-2 text-sm ${
                    notice.kind === "ok"
                      ? "border-ok/30 bg-ok/10 text-ink"
                      : "border-danger/30 bg-danger/10 text-danger"
                  }`}
                >
                  {notice.text}
                </div>
              ) : null}

              <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
                <button
                  className="btn-secondary"
                  disabled={isBusy || closed || !dirty}
                  onClick={() => run(o, "Save draft", async () => void (await save(o)))}
                >
                  <Save className="h-4 w-4" /> Save draft
                </button>
                <button
                  className="btn-primary"
                  disabled={isBusy || closed || !canApprove}
                  title={
                    closed
                      ? "This item is already closed"
                      : !canApprove
                        ? "Already approved or opened — use Open & Copy / Mark Posted"
                        : "Approve this draft for Open & Copy"
                  }
                  onClick={() =>
                    run(o, "Approve", async () => {
                      if (dirty || identityId !== (o.assigned_team_identity_id ?? "")) await save(o);
                      const r = await api.approve(o.id);
                      return r.result.message;
                    })
                  }
                >
                  <Check className="h-4 w-4" /> Approve Draft
                </button>
                <button
                  className="btn-primary"
                  disabled={isBusy || closed || !canOpen}
                  title={
                    closed
                      ? "This item is already closed"
                      : !(approved || opened)
                        ? "Approve the draft first"
                      : dirty
                        ? "Save your edits first"
                        : !identity?.usable
                          ? "Choose a usable identity"
                          : "Opens the source in the identity's Chrome profile and copies the draft"
                  }
                  onClick={() =>
                    run(o, "Open & Copy", async () => (await api.openAndCopy(o.id, identityId)).result.message)
                  }
                >
                  <ClipboardCopy className="h-4 w-4" /> Open &amp; Copy
                </button>
                <button
                  className="btn-secondary"
                  disabled={isBusy || closed || !canMark}
                  onClick={() =>
                    run(o, "Mark Posted", async () => {
                      await api.markPosted(o.id, { identity_id: identityId || undefined });
                      return "Marked posted — removed from active queue";
                    })
                  }
                >
                  <Send className="h-4 w-4" /> Mark Posted
                </button>
                <button
                  className="btn-secondary"
                  disabled={isBusy || closed || !canMark}
                  onClick={() => {
                    const reason = window.prompt("Why was this not posted?");
                    if (!reason || reason.trim().length < 2) return;
                    void run(o, "Not Posted", async () => {
                      await api.notPosted(o.id, reason.trim());
                      return "Recorded as not posted — removed from active queue";
                    });
                  }}
                >
                  Not Posted
                </button>
                <span className="mx-1 hidden h-6 w-px bg-line sm:block" />
                <button
                  className="btn-danger"
                  disabled={isBusy || closed}
                  onClick={() => run(o, "Reject", async () => void (await api.reject(o.id)))}
                >
                  <X className="h-4 w-4" /> Reject
                </button>
                <button
                  className="btn-ghost"
                  disabled={isBusy || closed}
                  onClick={() => run(o, "Mark Stale", async () => void (await api.stale(o.id)))}
                >
                  Mark Stale
                </button>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
