"use client";

import { useCallback, useEffect, useState } from "react";
import { Save } from "lucide-react";
import { ApiBanner } from "@/components/api-banner";
import { PageHeader } from "@/components/page-header";
import { api, type OctoSiftConfig } from "@/lib/api";
import { errorMessage } from "@/lib/utils";

function linesToList(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
}

function listToLines(items: unknown): string {
  if (!Array.isArray(items)) return "";
  return items.map(String).join("\n");
}

export default function RedditDiscoveryPage() {
  const [cfg, setCfg] = useState<OctoSiftConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const [oneLiner, setOneLiner] = useState("");
  const [short, setShort] = useState("");
  const [buyerPhrases, setBuyerPhrases] = useState("");
  const [neverReply, setNeverReply] = useState("");
  const [bestCustomer, setBestCustomer] = useState("");
  const [misconceptions, setMisconceptions] = useState("");
  const [subsText, setSubsText] = useState("");
  const [show, setShow] = useState(50);
  const [draft, setDraft] = useState(70);
  const [notify, setNotify] = useState(80);
  const [includeLinks, setIncludeLinks] = useState(true);
  const [length, setLength] = useState("medium");

  const apply = useCallback((c: OctoSiftConfig) => {
    setCfg(c);
    const p = c.profile ?? {};
    setOneLiner(String(p.one_liner ?? ""));
    setShort(String(p.short ?? ""));
    setBuyerPhrases(listToLines(p.buyer_phrases));
    setNeverReply(String(p.never_reply_to ?? ""));
    setBestCustomer(String(p.best_customer ?? ""));
    setMisconceptions(String(p.misconceptions ?? ""));
    setSubsText(
      (c.subreddits ?? [])
        .map((s) => (s.enabled === false ? `# ${s.name}` : s.name))
        .join("\n"),
    );
    const t = c.thresholds ?? {};
    setShow(Number(t.show ?? 50));
    setDraft(Number(t.draft ?? 70));
    setNotify(Number(t.notify ?? 80));
    const rp = c.reply_preferences ?? {};
    setIncludeLinks(rp.includeLinks !== false);
    setLength(String(rp.length ?? "medium"));
  }, []);

  const load = useCallback(async () => {
    try {
      apply(await api.octosiftConfig());
      setError(null);
    } catch (e) {
      setError(errorMessage(e));
    }
  }, [apply]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!cfg) return;
    setBusy(true);
    setMsg(null);
    try {
      const profile = {
        ...(cfg.profile ?? {}),
        one_liner: oneLiner.trim(),
        short: short.trim(),
        buyer_phrases: linesToList(buyerPhrases),
        never_reply_to: neverReply.trim(),
        best_customer: bestCustomer.trim(),
        misconceptions: misconceptions.trim(),
      };
      const subreddits = linesToList(subsText).map((line) => {
        const disabled = line.startsWith("#");
        const name = disabled ? line.replace(/^#\s*/, "") : line;
        return { name, enabled: !disabled };
      });
      const next = await api.saveOctosiftConfig({
        profile,
        subreddits,
        thresholds: { show, draft, notify },
        reply_preferences: { includeLinks, dmDrafts: null, length },
        mode: cfg.mode ?? "direct",
      });
      apply(next);
      setMsg({
        ok: true,
        text: "Synced to OctoSift. Enabled subreddits also update the live allowlist.",
      });
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Reddit discovery"
        description="Edit the OctoSift product profile and watched subreddits from here. Reply tone still lives in Prompt Studio."
      />
      {error ? <ApiBanner error={error} /> : null}

      {cfg && !cfg.ready ? (
        <p className="mb-4 rounded-xl border border-line bg-surface-muted px-4 py-3 text-sm text-ink-muted">
          {cfg.message || "OctoSift database is not ready yet."}
        </p>
      ) : null}

      <form onSubmit={save} className="grid gap-5 xl:grid-cols-[1.2fr_0.8fr]">
        <section className="panel-pad space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">
            Product profile
          </h2>
          <div>
            <label className="label">One-liner</label>
            <input className="field" value={oneLiner} onChange={(e) => setOneLiner(e.target.value)} />
          </div>
          <div>
            <label className="label">Short triage summary</label>
            <textarea
              className="field min-h-[110px]"
              required
              value={short}
              onChange={(e) => setShort(e.target.value)}
              placeholder="Under ~200 words — this is what OctoSift triage sees"
            />
          </div>
          <div>
            <label className="label">Buyer phrases (one per line)</label>
            <textarea
              className="field min-h-[120px] font-mono text-sm"
              value={buyerPhrases}
              onChange={(e) => setBuyerPhrases(e.target.value)}
            />
          </div>
          <div>
            <label className="label">Never reply to</label>
            <textarea
              className="field min-h-[70px]"
              value={neverReply}
              onChange={(e) => setNeverReply(e.target.value)}
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label">Best customer</label>
              <textarea
                className="field min-h-[80px]"
                value={bestCustomer}
                onChange={(e) => setBestCustomer(e.target.value)}
              />
            </div>
            <div>
              <label className="label">Misconceptions</label>
              <textarea
                className="field min-h-[80px]"
                value={misconceptions}
                onChange={(e) => setMisconceptions(e.target.value)}
              />
            </div>
          </div>
        </section>

        <div className="space-y-5">
          <section className="panel-pad space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">
              Watched subreddits
            </h2>
            <p className="text-xs text-ink-muted">
              One name per line. Prefix with <code className="font-mono">#</code> to keep watched but
              disabled. Enabled names sync to the live allowlist.
            </p>
            <textarea
              className="field min-h-[180px] font-mono text-sm"
              value={subsText}
              onChange={(e) => setSubsText(e.target.value)}
              placeholder={"anime\nCharacterRant\n#AskHistorians"}
            />
            {cfg?.runtime_allowlist?.length ? (
              <p className="text-xs text-ink-faint">
                Active allowlist: {cfg.runtime_allowlist.join(", ")}
              </p>
            ) : null}
          </section>

          <section className="panel-pad space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">
              Thresholds & reply prefs
            </h2>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="label">Show</label>
                <input
                  className="field"
                  type="number"
                  min={0}
                  max={100}
                  value={show}
                  onChange={(e) => setShow(Number(e.target.value))}
                />
              </div>
              <div>
                <label className="label">Draft</label>
                <input
                  className="field"
                  type="number"
                  min={0}
                  max={100}
                  value={draft}
                  onChange={(e) => setDraft(Number(e.target.value))}
                />
              </div>
              <div>
                <label className="label">Notify</label>
                <input
                  className="field"
                  type="number"
                  min={0}
                  max={100}
                  value={notify}
                  onChange={(e) => setNotify(Number(e.target.value))}
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={includeLinks}
                onChange={(e) => setIncludeLinks(e.target.checked)}
              />
              Include links in OctoSift drafts
            </label>
            <div>
              <label className="label">Reply length</label>
              <select className="field" value={length} onChange={(e) => setLength(e.target.value)}>
                <option value="short">short</option>
                <option value="medium">medium</option>
                <option value="detailed">detailed</option>
              </select>
            </div>
          </section>

          <div className="flex items-center gap-3">
            <button type="submit" className="btn-primary" disabled={busy || !cfg?.ready}>
              <Save className="mr-2 h-4 w-4" />
              {busy ? "Saving…" : "Save to OctoSift"}
            </button>
            {msg ? (
              <span className={`text-sm ${msg.ok ? "text-ok" : "text-danger"}`}>{msg.text}</span>
            ) : null}
          </div>
        </div>
      </form>
    </div>
  );
}
