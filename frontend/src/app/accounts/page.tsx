"use client";

import { useCallback, useEffect, useState } from "react";
import { FlaskConical, Power, ShieldCheck, ShieldOff } from "lucide-react";
import { ApiBanner } from "@/components/api-banner";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { StatusChip } from "@/components/status-chip";
import { api, type Identity } from "@/lib/api";
import { errorMessage, formatWhen } from "@/lib/utils";

type Notice = { kind: "ok" | "err"; text: string };
type Handle = Identity["platforms"][number];

function IdentityCard({ identity, onChanged }: { identity: Identity; onChanged: () => Promise<void> }) {
  const [label, setLabel] = useState(identity.label);
  const [exe, setExe] = useState(identity.profile.chrome_executable_path ?? "");
  const [dataDir, setDataDir] = useState(identity.profile.chrome_user_data_dir ?? "");
  const [profileDir, setProfileDir] = useState(identity.profile.chrome_profile_directory ?? "");
  const [handles, setHandles] = useState<Handle[]>(identity.platforms);
  const [scope, setScope] = useState(identity.consent_scope ?? "");
  const [disclosure, setDisclosure] = useState(identity.disclosure_text ?? "");
  const [dryRun, setDryRun] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);

  const act = async (name: string, fn: () => Promise<string | void>) => {
    setBusy(name);
    try {
      const msg = await fn();
      setNotice({ kind: "ok", text: msg || `${name} complete` });
      await onChanged();
    } catch (e) {
      setNotice({ kind: "err", text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  const setHandle = (platform: string, patch: Partial<Handle>) =>
    setHandles((hs) => hs.map((h) => (h.platform === platform ? { ...h, ...patch } : h)));

  const consentOk = identity.consent_confirmed && !identity.consent_revoked_at;

  return (
    <article className="panel-pad space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-lg font-semibold">{identity.label}</h2>
          <p className="text-xs text-ink-muted">{identity.owner_label ?? "No owner label"}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip value={identity.is_enabled ? "enabled" : "disabled"} />
          <span className={`chip ${consentOk ? "bg-ok/15 text-ok" : "bg-danger/10 text-danger"}`}>
            {consentOk ? "Consent confirmed" : identity.consent_revoked_at ? "Consent revoked" : "No consent"}
          </span>
          <span className={`chip ${identity.usable ? "bg-ok/15 text-ok" : "bg-surface-muted text-ink-muted"}`}>
            {identity.usable ? "Usable" : "Not usable"}
          </span>
        </div>
      </header>

      {!identity.usable ? <p className="text-xs text-ink-faint">{identity.usable_reason}</p> : null}

      <div className="grid grid-cols-3 gap-3 text-center">
        {(
          [
            ["Posted", identity.activity.posted],
            ["Opened", identity.activity.opened],
            ["Not posted", identity.activity.not_posted],
          ] as const
        ).map(([name, n]) => (
          <div key={name} className="rounded-xl border border-line bg-surface-muted py-2">
            <div className="text-xl font-semibold">{n}</div>
            <div className="text-[10px] uppercase tracking-wide text-ink-faint">{name}</div>
          </div>
        ))}
      </div>

      <section className="space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-[0.08em] text-ink-faint">Consent</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label">Scope</label>
            <input
              className="field"
              value={scope}
              placeholder="e.g. Draft & manual post on my behalf"
              onChange={(e) => setScope(e.target.value)}
            />
          </div>
          <div>
            <label className="label">Disclosure text</label>
            <input
              className="field"
              value={disclosure}
              placeholder="Shown when disclosure is required"
              onChange={(e) => setDisclosure(e.target.value)}
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            className="btn-primary"
            disabled={busy !== null}
            onClick={() =>
              act("Consent", async () => {
                await api.consent(identity.id, {
                  consent_confirmed: true,
                  consent_scope: scope || undefined,
                  disclosure_text: disclosure || undefined,
                  delegated_management_disclosed: true,
                });
                return "Consent confirmed";
              })
            }
          >
            <ShieldCheck className="h-4 w-4" /> Confirm consent
          </button>
          <button
            className="btn-danger"
            disabled={busy !== null || !identity.consent_confirmed}
            onClick={() => {
              if (!window.confirm("Revoke consent? This also disables the identity.")) return;
              void act("Revoke", async () => {
                await api.consent(identity.id, { consent_confirmed: false });
                return "Consent revoked and identity disabled";
              });
            }}
          >
            <ShieldOff className="h-4 w-4" /> Revoke
          </button>
          <span className="text-xs text-ink-faint">
            Recorded {formatWhen(identity.consent_recorded_at)}
            {identity.consent_revoked_at ? ` · revoked ${formatWhen(identity.consent_revoked_at)}` : ""}
          </span>
        </div>
      </section>

      <section className="space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-[0.08em] text-ink-faint">Chrome profile</h3>
        <div>
          <label className="label">Executable path</label>
          <input
            className="field font-mono"
            value={exe}
            placeholder="C:\Program Files\Google\Chrome\Application\chrome.exe"
            onChange={(e) => setExe(e.target.value)}
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label">User data dir</label>
            <input
              className="field font-mono"
              value={dataDir}
              placeholder="C:\Users\you\AppData\Local\Google\Chrome\User Data"
              onChange={(e) => setDataDir(e.target.value)}
            />
          </div>
          <div>
            <label className="label">Profile directory</label>
            <input
              className="field font-mono"
              value={profileDir}
              placeholder="Profile 1"
              onChange={(e) => setProfileDir(e.target.value)}
            />
          </div>
        </div>
        <p className="text-xs text-ink-faint">Last tested {formatWhen(identity.profile.last_profile_tested_at)}</p>
      </section>

      {handles.length ? (
        <section className="space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-[0.08em] text-ink-faint">Platform handles</h3>
          {handles.map((h) => (
            <div key={h.platform} className="grid items-end gap-3 sm:grid-cols-[110px_1fr_1fr_auto]">
              <div className="pb-2 text-sm font-medium capitalize">{h.platform}</div>
              <div>
                <label className="label">Username</label>
                <input
                  className="field"
                  value={h.username ?? ""}
                  onChange={(e) => setHandle(h.platform, { username: e.target.value })}
                />
              </div>
              <div>
                <label className="label">{h.platform === "youtube" ? "Handle / channel ID" : "Handle"}</label>
                <input
                  className="field"
                  value={(h.platform === "youtube" ? h.channel_id : h.handle) ?? ""}
                  onChange={(e) =>
                    setHandle(h.platform, h.platform === "youtube" ? { channel_id: e.target.value } : { handle: e.target.value })
                  }
                />
              </div>
              <div className="pb-2">
                <StatusChip value={h.verification_status || "new"} />
              </div>
            </div>
          ))}
        </section>
      ) : null}

      <section className="space-y-2 rounded-xl border border-line bg-surface-muted p-3">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="h-4 w-4 accent-[var(--brand)]"
            checked={dryRun}
            onChange={(e) => setDryRun(e.target.checked)}
          />
          Dry run (default)
        </label>
        <p className="text-xs text-ink-muted">
          Dry run builds the Chrome launch command without opening a window. Untick to open YouTube in this profile
          and confirm the signed-in account manually.
        </p>
      </section>

      {notice ? (
        <div
          className={`rounded-xl border px-3 py-2 text-sm ${
            notice.kind === "ok" ? "border-ok/30 bg-ok/10 text-ink" : "border-danger/30 bg-danger/10 text-danger"
          }`}
        >
          {notice.text}
        </div>
      ) : null}

      <footer className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        <button
          className="btn-primary"
          disabled={busy !== null}
          onClick={() =>
            act("Save", async () => {
              await api.updateIdentity(identity.id, {
                label,
                profile: {
                  chrome_executable_path: exe,
                  chrome_user_data_dir: dataDir,
                  chrome_profile_directory: profileDir,
                },
                platforms: handles.map((h) => ({
                  platform: h.platform,
                  username: h.username,
                  handle: h.handle,
                  channel_id: h.channel_id,
                })),
              });
              return "Saved";
            })
          }
        >
          Save changes
        </button>
        <button
          className="btn-secondary"
          disabled={busy !== null}
          onClick={() =>
            act("Test Profile", async () => {
              const r = await api.testProfile(identity.id, dryRun);
              return `${r.ok ? "OK" : "Failed"}: ${r.message}`;
            })
          }
        >
          <FlaskConical className="h-4 w-4" /> Test Profile
        </button>
        <button
          className={identity.is_enabled ? "btn-ghost" : "btn-secondary"}
          disabled={busy !== null || (!identity.is_enabled && !consentOk)}
          title={!identity.is_enabled && !consentOk ? "Confirm consent before enabling" : undefined}
          onClick={() =>
            act(identity.is_enabled ? "Disable" : "Enable", async () => {
              await api.updateIdentity(identity.id, { is_enabled: !identity.is_enabled });
            })
          }
        >
          <Power className="h-4 w-4" /> {identity.is_enabled ? "Disable" : "Enable"}
        </button>
        <label className="ml-auto flex items-center gap-2 text-xs text-ink-faint">
          Display label
          <input className="field w-44 py-1" value={label} onChange={(e) => setLabel(e.target.value)} />
        </label>
      </footer>
    </article>
  );
}

export default function AccountsPage() {
  const [identities, setIdentities] = useState<Identity[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    try {
      setIdentities((await api.identities()).identities);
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
      <PageHeader
        title="Accounts"
        description="Four team identities. Each needs recorded consent and a Chrome profile you've signed into yourself before it can Open & Copy."
      />
      {error ? <ApiBanner error={error} /> : null}
      {loaded && !error && identities.length === 0 ? (
        <EmptyState title="No identities" body="Team identities are seeded from config on first API load." />
      ) : null}
      <div className="grid gap-5 2xl:grid-cols-2">
        {identities.map((i) => (
          <IdentityCard key={i.id} identity={i} onChanged={load} />
        ))}
      </div>
    </div>
  );
}
