"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiBanner } from "@/components/api-banner";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { api } from "@/lib/api";
import { PLATFORMS, errorMessage, formatWhen } from "@/lib/utils";

type Community = Awaited<ReturnType<typeof api.communities>>["communities"][number];

const POLICIES = ["unknown", "allowed", "restricted", "prohibited"];
const POLICY_STYLE: Record<string, string> = {
  allowed: "bg-ok/15 text-ok",
  prohibited: "bg-danger/10 text-danger",
  restricted: "bg-brand-soft text-brand",
};

export default function CommunitiesPage() {
  const [rows, setRows] = useState<Community[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [platform, setPlatform] = useState<string>("reddit");
  const [name, setName] = useState("");
  const [policy, setPolicy] = useState("unknown");
  const [rule, setRule] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      setRows((await api.communities()).communities);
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

  const create = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    try {
      await api.createCommunity({
        platform,
        community_name: name.trim(),
        promotion_policy: policy,
        rule_excerpt: rule.trim() || undefined,
      });
      setName("");
      setRule("");
      setPolicy("unknown");
      setMsg({ ok: true, text: "Community added" });
      await load();
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  };

  const setRowPolicy = async (id: string, next: string) => {
    try {
      await api.updateCommunity(id, { promotion_policy: next });
      await load();
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) });
    }
  };

  return (
    <div>
      <PageHeader
        title="Communities"
        description="Record each community's promotion policy so drafts respect local rules. Unknown means no Oldo mention."
      />
      {error ? <ApiBanner error={error} /> : null}

      <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
        <form onSubmit={create} className="panel-pad h-fit space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Add community</h2>
          <div>
            <label className="label">Platform</label>
            <select className="field" value={platform} onChange={(e) => setPlatform(e.target.value)}>
              {PLATFORMS.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Name</label>
            <input
              className="field"
              required
              value={name}
              placeholder="e.g. r/personalfinance"
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div>
            <label className="label">Promotion policy</label>
            <select className="field" value={policy} onChange={(e) => setPolicy(e.target.value)}>
              {POLICIES.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Rule excerpt</label>
            <textarea
              className="field min-h-[90px]"
              value={rule}
              placeholder="Paste the relevant self-promotion rule"
              onChange={(e) => setRule(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-3">
            <button className="btn-primary" disabled={busy || !name.trim()}>
              Add community
            </button>
            {msg ? <span className={`text-sm ${msg.ok ? "text-ok" : "text-danger"}`}>{msg.text}</span> : null}
          </div>
        </form>

        <div className="space-y-3">
          {loaded && !error && rows.length === 0 ? (
            <EmptyState title="No communities yet" body="Add the first community to start tracking its rules." />
          ) : null}
          {rows.map((c) => (
            <article key={c.id} className="panel-pad space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="chip bg-brand-soft capitalize text-brand">{c.platform}</span>
                  <h3 className="font-semibold">{c.community_name}</h3>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`chip capitalize ${POLICY_STYLE[c.promotion_policy] ?? "bg-surface-muted text-ink-muted"}`}>
                    {c.promotion_policy}
                  </span>
                  <select
                    aria-label="Change policy"
                    className="field w-auto py-1"
                    value={c.promotion_policy}
                    onChange={(e) => void setRowPolicy(c.id, e.target.value)}
                  >
                    {Array.from(new Set([...POLICIES, c.promotion_policy])).map((p) => (
                      <option key={p}>{p}</option>
                    ))}
                  </select>
                </div>
              </div>
              {c.rule_excerpt ? <p className="text-sm text-ink-muted">{c.rule_excerpt}</p> : null}
              <p className="text-xs text-ink-faint">Last checked {formatWhen(c.last_checked_at)}</p>
            </article>
          ))}
        </div>
      </div>
    </div>
  );
}
