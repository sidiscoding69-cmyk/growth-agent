"use client";

import Link from "next/link";
import { useState } from "react";
import { PageHeader } from "@/components/page-header";
import { api } from "@/lib/api";
import { PLATFORMS, errorMessage } from "@/lib/utils";

export default function IntakePage() {
  const [platform, setPlatform] = useState<string>("reddit");
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [excerpt, setExcerpt] = useState("");
  const [community, setCommunity] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string; raw?: unknown } | null>(null);

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    try {
      const raw = await api.intake({
        platform,
        url: url.trim(),
        title: title.trim() || undefined,
        excerpt: excerpt.trim() || undefined,
        community_name: community.trim() || undefined,
      });
      setResult({ ok: true, text: "Added to the review queue.", raw });
      setUrl("");
      setTitle("");
      setExcerpt("");
    } catch (e) {
      setResult({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Manual Intake"
        description="Paste a URL you found yourself. It is scored and drafted like any other opportunity, then waits for review."
        actions={
          <Link href="/review" className="btn-secondary">
            Review queue
          </Link>
        }
      />
      <form onSubmit={submit} className="panel-pad max-w-3xl space-y-4">
        <div className="grid gap-4 sm:grid-cols-[180px_1fr]">
          <div>
            <label className="label">Platform</label>
            <select className="field" value={platform} onChange={(e) => setPlatform(e.target.value)}>
              {PLATFORMS.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">URL</label>
            <input
              className="field"
              type="url"
              required
              minLength={12}
              value={url}
              placeholder="https://…"
              onChange={(e) => setUrl(e.target.value)}
            />
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label">Title</label>
            <input className="field" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div>
            <label className="label">Community</label>
            <input
              className="field"
              value={community}
              placeholder="e.g. r/personalfinance"
              onChange={(e) => setCommunity(e.target.value)}
            />
          </div>
        </div>
        <div>
          <label className="label">Excerpt</label>
          <textarea
            className="field min-h-[120px]"
            value={excerpt}
            placeholder="Paste the post or comment text so the draft has context"
            onChange={(e) => setExcerpt(e.target.value)}
          />
        </div>
        <div className="flex items-center gap-3">
          <button className="btn-primary" disabled={busy || url.trim().length < 12}>
            {busy ? "Adding…" : "Add to queue"}
          </button>
          {result ? (
            <span className={`text-sm ${result.ok ? "text-ok" : "text-danger"}`}>{result.text}</span>
          ) : null}
        </div>
      </form>
    </div>
  );
}
