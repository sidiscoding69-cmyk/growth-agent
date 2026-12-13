const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8787/api";

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : `API ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      detail = await res.json();
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export type TodayOverview = {
  next_batches: { name: string; window: string }[];
  last_run: {
    id: string;
    batch_name: string;
    status: string;
    dry_run: boolean;
    started_at: string | null;
    ended_at: string | null;
    warnings: unknown[];
    adapter_statuses: Record<string, unknown>;
  } | null;
  funnel: {
    awaiting_review: number;
    approved: number;
    opened: number;
    posted: number;
    by_status: Record<string, number>;
    by_platform: Record<string, number>;
  };
  identities: { total: number; enabled: number };
  spend: {
    day_actual_usd: number;
    day_reserved_usd: number;
    month_actual_usd: number;
    limits: { run: number; day: number; month: number };
  };
  trend_brief: {
    brief_date: string;
    topic_count: number;
    topics: unknown[];
  } | null;
  doctor: Record<string, unknown>;
  auto_post_supported: boolean;
};

export type Identity = {
  id: string;
  label: string;
  owner_label: string | null;
  consent_confirmed: boolean;
  consent_recorded_at: string | null;
  consent_scope: string | null;
  consent_revoked_at: string | null;
  disclosure_text: string | null;
  delegated_management_disclosed: boolean;
  is_enabled: boolean;
  usable: boolean;
  usable_reason: string;
  profile: {
    chrome_executable_path: string | null;
    chrome_user_data_dir: string | null;
    chrome_profile_directory: string | null;
    last_profile_tested_at: string | null;
  };
  platforms: {
    platform: string;
    username: string | null;
    handle: string | null;
    channel_id: string | null;
    verification_status: string;
  }[];
  activity: { posted: number; opened: number; not_posted: number };
};

export type Opportunity = {
  id: string;
  platform: string;
  source_adapter: string;
  source_url: string;
  community_name: string | null;
  title: string | null;
  content_excerpt: string | null;
  published_at: string | null;
  discovered_at: string | null;
  campaign_id: string | null;
  relevance_score: number;
  conversation_score: number;
  engagement_quality_score: number;
  promotion_suitability_score: number;
  overall_score: number;
  reason_selected: string | null;
  draft_text: string | null;
  disclosure_required: boolean;
  promotion_allowed: string;
  review_status: string;
  assigned_team_identity_id: string | null;
  engagement: {
    id: string;
    posted_status: string;
    opened_at: string | null;
    posted_at: string | null;
    posted_url: string | null;
    not_posted_reason: string | null;
    team_identity_id: string;
  } | null;
};

export type Campaign = {
  id: string;
  name: string;
  objective: string | null;
  enabled: boolean;
  platforms: string[];
  topics: string[];
  keywords: string[];
  include_terms: string[];
  exclude_terms: string[];
  priority: string;
  freshness_days: number;
};

export type PromptProfile = {
  id: string;
  name: string;
  stage: string;
  platform: string | null;
  active_version_id: string | null;
  active_body: string | null;
  active_structured: Record<string, unknown>;
  versions: {
    id: string;
    version_number: number;
    change_note: string | null;
    author_label: string | null;
    created_at: string | null;
    is_active: boolean;
  }[];
};

export type OctoSiftConfig = {
  ready: boolean;
  db_path: string;
  product_id: string;
  product_exists?: boolean;
  mode?: string;
  updated_at?: number | null;
  profile: Record<string, unknown>;
  subreddits: { name: string; enabled: boolean }[];
  thresholds: { show?: number; draft?: number; notify?: number };
  reply_preferences: {
    includeLinks?: boolean;
    dmDrafts?: boolean | null;
    length?: string;
  };
  runtime_allowlist: string[];
  message?: string | null;
};

export const api = {
  today: () => request<TodayOverview>("/dashboard/today"),
  identities: () => request<{ identities: Identity[] }>("/identities"),
  updateIdentity: (id: string, body: unknown) =>
    request<Identity>(`/identities/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  consent: (id: string, body: unknown) =>
    request<Identity>(`/identities/${id}/consent`, { method: "POST", body: JSON.stringify(body) }),
  testProfile: (id: string, dryRun = false) =>
    request<{ ok: boolean; status: string; message: string }>(
      `/identities/${id}/test-profile?dry_run=${dryRun}`,
      { method: "POST" },
    ),
  opportunities: (status?: string) =>
    request<{ opportunities: Opportunity[]; count: number }>(
      `/opportunities${status ? `?status=${encodeURIComponent(status)}` : ""}`,
    ),
  updateOpportunity: (id: string, body: unknown) =>
    request<Opportunity>(`/opportunities/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  approve: (id: string) =>
    request<{ result: { ok: boolean; message: string }; opportunity: Opportunity }>(
      `/opportunities/${id}/approve`,
      { method: "POST" },
    ),
  reject: (id: string) =>
    request<{ opportunity: Opportunity }>(`/opportunities/${id}/reject`, { method: "POST" }),
  stale: (id: string) =>
    request<{ opportunity: Opportunity }>(`/opportunities/${id}/stale`, { method: "POST" }),
  openAndCopy: (id: string, identityId: string, dryRun = false) =>
    request<{ result: { ok: boolean; message: string }; opportunity: Opportunity }>(
      `/opportunities/${id}/open-and-copy`,
      {
        method: "POST",
        body: JSON.stringify({ identity_id: identityId, dry_run: dryRun }),
      },
    ),
  markPosted: (id: string, body: unknown = {}) =>
    request<{ opportunity: Opportunity }>(`/opportunities/${id}/mark-posted`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  notPosted: (id: string, reason: string) =>
    request<{ opportunity: Opportunity }>(`/opportunities/${id}/not-posted`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  campaigns: () => request<{ campaigns: Campaign[] }>("/campaigns"),
  updateCampaign: (id: string, body: unknown) =>
    request<Campaign>(`/campaigns/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  prompts: () => request<{ profiles: PromptProfile[] }>("/prompts"),
  savePromptVersion: (id: string, body: unknown) =>
    request<PromptProfile>(`/prompts/${id}/versions`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  activatePrompt: (profileId: string, versionId: string) =>
    request<PromptProfile>(`/prompts/${profileId}/activate/${versionId}`, { method: "POST" }),
  runBrief: () =>
    request<{
      id: string;
      natural_language: string;
      structured: Record<string, unknown>;
      effective_prompt_snapshot: Record<string, unknown>;
    }>("/prompt-studio/run-brief"),
  saveRunBrief: (body: unknown) =>
    request<{
      natural_language: string;
      structured: Record<string, unknown>;
      effective_prompt_snapshot: Record<string, unknown>;
    }>("/prompt-studio/run-brief", { method: "PUT", body: JSON.stringify(body) }),
  playground: (body: unknown) =>
    request<{ preview: string; composed_prompt: string; cloud_note: string }>(
      "/prompt-studio/playground",
      { method: "POST", body: JSON.stringify(body) },
    ),
  trends: () =>
    request<{
      brief: { brief_date: string; research_brief: string | null } | null;
      topics: unknown[];
      evidence: unknown[];
    }>("/trends"),
  communities: () =>
    request<{
      communities: {
        id: string;
        platform: string;
        community_name: string;
        rule_excerpt: string | null;
        promotion_policy: string;
        last_checked_at: string | null;
      }[];
    }>("/communities"),
  createCommunity: (body: unknown) =>
    request("/communities", { method: "POST", body: JSON.stringify(body) }),
  updateCommunity: (id: string, body: unknown) =>
    request(`/communities/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  runs: () =>
    request<{
      runs: {
        id: string;
        batch_name: string;
        status: string;
        dry_run: boolean;
        started_at: string | null;
        ended_at: string | null;
        warnings: unknown[];
        adapter_statuses: Record<string, unknown>;
      }[];
    }>("/runs"),
  audit: () =>
    request<{
      events: {
        id: string;
        action: string;
        object_type: string | null;
        object_id: string | null;
        identity_id: string | null;
        result: string | null;
        created_at: string | null;
      }[];
    }>("/audit"),
  settings: () => request<Record<string, unknown>>("/settings"),
  doctor: () => request<Record<string, unknown>>("/doctor"),
  intake: (body: unknown) => request("/intake", { method: "POST", body: JSON.stringify(body) }),
  octosiftConfig: () => request<OctoSiftConfig>("/octosift/config"),
  saveOctosiftConfig: (body: unknown) =>
    request<OctoSiftConfig>("/octosift/config", { method: "PUT", body: JSON.stringify(body) }),
};
