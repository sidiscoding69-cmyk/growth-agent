"use client";

import { useCallback, useEffect, useState } from "react";
import { Play, Save } from "lucide-react";
import { ApiBanner } from "@/components/api-banner";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { api, type PromptProfile } from "@/lib/api";
import { errorMessage, formatWhen } from "@/lib/utils";

type Brief = Awaited<ReturnType<typeof api.runBrief>>;

const CONTROLS: { key: string; label: string; options: string[] }[] = [
  { key: "tone", label: "Tone", options: ["thoughtful", "casual", "concise", "expert", "friendly"] },
  { key: "draft_length", label: "Length", options: ["1-2 sentences", "2-3 sentences", "short paragraph", "detailed"] },
  { key: "oldo_mention", label: "Oldo mention", options: ["never", "only_when_relevant", "when_allowed"] },
  { key: "language", label: "Language", options: ["English", "Hindi", "Spanish", "French", "German"] },
  { key: "recency", label: "Recency", options: ["24h", "3d", "7d", "14d", "30d"] },
];

const withCurrent = (options: string[], current: unknown) =>
  typeof current === "string" && current && !options.includes(current) ? [current, ...options] : options;

function Notice({ n }: { n: { ok: boolean; text: string } | null }) {
  if (!n) return null;
  return <span className={`text-sm ${n.ok ? "text-ok" : "text-danger"}`}>{n.text}</span>;
}

export default function PromptStudioPage() {
  const [error, setError] = useState<string | null>(null);
  const [brief, setBrief] = useState<Brief | null>(null);
  const [nl, setNl] = useState("");
  const [structured, setStructured] = useState<Record<string, unknown>>({});
  const [briefMsg, setBriefMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [profiles, setProfiles] = useState<PromptProfile[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [body, setBody] = useState("");
  const [note, setNote] = useState("");
  const [profMsg, setProfMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [fixture, setFixture] = useState("");
  const [play, setPlay] = useState<{ preview: string; composed_prompt: string; cloud_note: string } | null>(null);
  const [playMsg, setPlayMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const selected = profiles.find((p) => p.id === selectedId) ?? null;

  const applyBrief = (b: Brief) => {
    setBrief(b);
    setNl(b.natural_language ?? "");
    setStructured(b.structured ?? {});
  };

  const loadProfiles = useCallback(async (keepId?: string) => {
    const { profiles: ps } = await api.prompts();
    setProfiles(ps);
    const id = keepId ?? ps[0]?.id ?? "";
    setSelectedId((cur) => (cur && ps.some((p) => p.id === cur) ? cur : id));
    return ps;
  }, []);

  useEffect(() => {
    Promise.all([api.runBrief(), loadProfiles()])
      .then(([b]) => applyBrief(b))
      .catch((e) => setError(errorMessage(e)));
  }, [loadProfiles]);

  useEffect(() => {
    setBody(selected?.active_body ?? "");
    setNote("");
    setProfMsg(null);
  }, [selected?.id, selected?.active_version_id, selected?.active_body]);

  const saveBrief = async () => {
    setBusy("brief");
    try {
      const b = await api.saveRunBrief({ natural_language: nl, structured, batch_name: "manual" });
      setBrief((prev) => ({ ...(prev as Brief), ...b }));
      setBriefMsg({ ok: true, text: "Run brief saved" });
    } catch (e) {
      setBriefMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  const saveVersion = async () => {
    if (!selected) return;
    setBusy("version");
    try {
      await api.savePromptVersion(selected.id, { body, change_note: note || undefined, activate: true });
      await loadProfiles(selected.id);
      setProfMsg({ ok: true, text: "New version saved and activated" });
    } catch (e) {
      setProfMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  const activate = async (versionId: string) => {
    if (!selected) return;
    setBusy("activate");
    try {
      await api.activatePrompt(selected.id, versionId);
      await loadProfiles(selected.id);
      setProfMsg({ ok: true, text: "Version activated" });
    } catch (e) {
      setProfMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  const runPlayground = async () => {
    if (!selected) return;
    setBusy("play");
    try {
      setPlay(await api.playground({ profile_id: selected.id, fixture_text: fixture, use_cloud: false }));
      setPlayMsg(null);
    } catch (e) {
      setPlayMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Prompt Studio"
        description="Steer the next batch with a run brief and tune prompt profiles. Live drafting uses drafting_reddit / brand facts. Reddit discovery knobs are on the Reddit discovery page."
      />
      {error ? <ApiBanner error={error} /> : null}

      <section className="grid gap-5 xl:grid-cols-2">
        <div className="panel-pad space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Run brief</h2>
          <div>
            <label className="label">Natural language brief</label>
            <textarea
              className="field min-h-[120px]"
              value={nl}
              placeholder="e.g. Focus on people asking about tracking shared expenses; avoid anything older than a week."
              onChange={(e) => setNl(e.target.value)}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {CONTROLS.map((c) => (
              <div key={c.key}>
                <label className="label">{c.label}</label>
                <select
                  className="field"
                  value={String(structured[c.key] ?? c.options[0])}
                  onChange={(e) => setStructured((s) => ({ ...s, [c.key]: e.target.value }))}
                >
                  {withCurrent(c.options, structured[c.key]).map((o) => (
                    <option key={o} value={o}>
                      {o.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          <div className="flex items-center gap-3">
            <button className="btn-primary" disabled={busy !== null} onClick={() => void saveBrief()}>
              <Save className="h-4 w-4" /> Save run brief
            </button>
            <Notice n={briefMsg} />
          </div>
        </div>

        <div className="panel-pad space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Effective preview</h2>
          <p className="text-xs text-ink-muted">
            Snapshot of what the next batch will use. Refreshes when you save the run brief.
          </p>
          <pre className="max-h-[420px] overflow-auto rounded-xl border border-line bg-surface-muted p-3 font-mono text-xs leading-relaxed">
            {brief && Object.keys(brief.effective_prompt_snapshot ?? {}).length
              ? JSON.stringify(brief.effective_prompt_snapshot, null, 2)
              : "Save the run brief to generate a preview."}
          </pre>
        </div>
      </section>

      <section className="space-y-4">
        <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Prompt profiles</h2>
        {profiles.length === 0 ? (
          <EmptyState title="No prompt profiles" body="Default profiles are created when the API first loads." />
        ) : (
          <div className="grid gap-5 lg:grid-cols-[260px_1fr]">
            <ul className="panel-pad space-y-1 p-2">
              {profiles.map((p) => (
                <li key={p.id}>
                  <button
                    onClick={() => setSelectedId(p.id)}
                    className={`w-full rounded-xl px-3 py-2 text-left text-sm transition ${
                      p.id === selectedId ? "bg-brand-soft text-brand" : "text-ink-muted hover:bg-surface-muted"
                    }`}
                  >
                    <div className="font-medium">{p.name}</div>
                    <div className="text-xs opacity-70">
                      {p.stage}
                      {p.platform ? ` · ${p.platform}` : ""}
                    </div>
                  </button>
                </li>
              ))}
            </ul>

            {selected ? (
              <div className="panel-pad space-y-4">
                <div>
                  <label className="label">Active body — {selected.name}</label>
                  <textarea
                    className="field min-h-[220px] font-mono text-xs"
                    value={body}
                    onChange={(e) => setBody(e.target.value)}
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
                  <div>
                    <label className="label">Change note</label>
                    <input className="field" value={note} onChange={(e) => setNote(e.target.value)} />
                  </div>
                  <button
                    className="btn-primary"
                    disabled={busy !== null || !body.trim() || body === (selected.active_body ?? "")}
                    onClick={() => void saveVersion()}
                  >
                    <Save className="h-4 w-4" /> Save version
                  </button>
                </div>
                <Notice n={profMsg} />

                <div>
                  <div className="label">Versions</div>
                  <ul className="divide-y divide-line rounded-xl border border-line">
                    {[...selected.versions]
                      .sort((a, b) => b.version_number - a.version_number)
                      .map((v) => (
                        <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
                          <div>
                            <span className="font-medium">v{v.version_number}</span>{" "}
                            <span className="text-ink-muted">{v.change_note || "No note"}</span>
                            <div className="text-xs text-ink-faint">
                              {v.author_label ?? "—"} · {formatWhen(v.created_at)}
                            </div>
                          </div>
                          {v.is_active ? (
                            <span className="chip bg-ok/15 text-ok">Active</span>
                          ) : (
                            <button
                              className="btn-ghost py-1"
                              disabled={busy !== null}
                              onClick={() => void activate(v.id)}
                            >
                              Activate
                            </button>
                          )}
                        </li>
                      ))}
                  </ul>
                </div>
              </div>
            ) : null}
          </div>
        )}
      </section>

      <section className="panel-pad space-y-4">
        <h2 className="text-sm font-semibold uppercase tracking-[0.08em] text-ink-faint">Playground</h2>
        <p className="text-xs text-ink-muted">
          Composes the selected profile against fixture text as untrusted content. Local preview only — no cloud spend,
          no publishing.
        </p>
        <textarea
          className="field min-h-[100px]"
          value={fixture}
          placeholder="Paste a sample post or comment to test against…"
          onChange={(e) => setFixture(e.target.value)}
        />
        <div className="flex items-center gap-3">
          <button
            className="btn-secondary"
            disabled={busy !== null || !selected || !fixture.trim()}
            onClick={() => void runPlayground()}
          >
            <Play className="h-4 w-4" /> Run against {selected?.name ?? "profile"}
          </button>
          <Notice n={playMsg} />
        </div>
        {play ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <div className="label">Preview</div>
              <p className="rounded-xl border border-line bg-surface-muted p-3 text-sm">{play.preview}</p>
              <p className="mt-2 text-xs text-ink-faint">{play.cloud_note}</p>
            </div>
            <div>
              <div className="label">Composed prompt</div>
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-xl border border-line bg-surface-muted p-3 font-mono text-xs">
                {play.composed_prompt}
              </pre>
            </div>
          </div>
        ) : null}
      </section>
    </div>
  );
}
