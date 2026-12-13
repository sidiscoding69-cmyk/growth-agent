"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiBanner } from "@/components/api-banner";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { StatusChip } from "@/components/status-chip";
import { api, type Campaign } from "@/lib/api";
import { PLATFORMS, errorMessage, splitList } from "@/lib/utils";

type Form = {
  name: string;
  enabled: boolean;
  platforms: string[];
  topics: string;
  keywords: string;
  priority: string;
  freshness_days: number;
  objective: string;
};

const PRIORITIES = ["low", "medium", "high"];

const toForm = (c: Campaign): Form => ({
  name: c.name,
  enabled: c.enabled,
  platforms: c.platforms,
  topics: c.topics.join(", "),
  keywords: c.keywords.join(", "),
  priority: c.priority,
  freshness_days: c.freshness_days,
  objective: c.objective ?? "",
});

function CampaignCard({ campaign, onSaved }: { campaign: Campaign; onSaved: () => Promise<void> }) {
  const [f, setF] = useState<Form>(() => toForm(campaign));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((p) => ({ ...p, [k]: v }));

  const togglePlatform = (p: string) =>
    set("platforms", f.platforms.includes(p) ? f.platforms.filter((x) => x !== p) : [...f.platforms, p]);

  const save = async () => {
    setBusy(true);
    try {
      await api.updateCampaign(campaign.id, {
        name: f.name,
        enabled: f.enabled,
        platforms: f.platforms,
        topics: splitList(f.topics),
        keywords: splitList(f.keywords),
        priority: f.priority,
        freshness_days: f.freshness_days,
        objective: f.objective,
      });
      setMsg({ ok: true, text: "Saved" });
      await onSaved();
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="panel-pad space-y-4">
      <div className="flex items-center justify-between gap-3">
        <input
          className="field max-w-md font-display text-base font-semibold"
          value={f.name}
          aria-label="Campaign name"
          onChange={(e) => set("name", e.target.value)}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="h-4 w-4 accent-[var(--brand)]"
            checked={f.enabled}
            onChange={(e) => set("enabled", e.target.checked)}
          />
          <StatusChip value={f.enabled ? "enabled" : "disabled"} />
        </label>
      </div>

      <div>
        <div className="label">Platforms</div>
        <div className="flex flex-wrap gap-2">
          {Array.from(new Set([...PLATFORMS, ...f.platforms])).map((p) => {
            const on = f.platforms.includes(p);
            return (
              <button
                key={p}
                type="button"
                onClick={() => togglePlatform(p)}
                className={`chip border capitalize transition ${
                  on ? "border-brand bg-brand-soft text-brand" : "border-line bg-surface-muted text-ink-muted"
                }`}
              >
                {p}
              </button>
            );
          })}
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <label className="label">Topics (comma separated)</label>
          <textarea className="field min-h-[72px]" value={f.topics} onChange={(e) => set("topics", e.target.value)} />
        </div>
        <div>
          <label className="label">Keywords (comma separated)</label>
          <textarea className="field min-h-[72px]" value={f.keywords} onChange={(e) => set("keywords", e.target.value)} />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-4">
        <div>
          <label className="label">Priority</label>
          <select className="field" value={f.priority} onChange={(e) => set("priority", e.target.value)}>
            {Array.from(new Set([...PRIORITIES, f.priority])).map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label">Freshness (days)</label>
          <input
            type="number"
            min={1}
            max={90}
            className="field"
            value={f.freshness_days}
            onChange={(e) => set("freshness_days", Math.min(90, Math.max(1, Number(e.target.value) || 1)))}
          />
        </div>
        <div className="md:col-span-2">
          <label className="label">Objective</label>
          <input className="field" value={f.objective} onChange={(e) => set("objective", e.target.value)} />
        </div>
      </div>

      <div className="flex items-center gap-3 border-t border-line pt-4">
        <button className="btn-primary" disabled={busy || !f.name.trim()} onClick={() => void save()}>
          Save campaign
        </button>
        <button className="btn-ghost" disabled={busy} onClick={() => setF(toForm(campaign))}>
          Reset
        </button>
        {msg ? <span className={`text-sm ${msg.ok ? "text-ok" : "text-danger"}`}>{msg.text}</span> : null}
      </div>
    </article>
  );
}

export default function CampaignsPage() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    try {
      setCampaigns((await api.campaigns()).campaigns);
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

  return (
    <div>
      <PageHeader title="Campaigns" description="Control what each batch searches for and how fresh results must be." />
      {error ? <ApiBanner error={error} /> : null}
      {loaded && !error && campaigns.length === 0 ? (
        <EmptyState title="No campaigns" body="Campaigns are seeded from config when the API first loads." />
      ) : null}
      <div className="space-y-5">
        {campaigns.map((c) => (
          <CampaignCard key={c.id} campaign={c} onSaved={load} />
        ))}
      </div>
    </div>
  );
}
