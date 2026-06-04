const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8787";

function formatApiError(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => (typeof item === "object" && item && "msg" in item ? String(item.msg) : String(item))).join("; ");
  }
  return fallback;
}

export async function api<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(formatApiError(err.detail, res.statusText));
  }
  return res.json();
}

export function oauthLoginUrl(style?: "plain" | "slash", scope?: string) {
  const qs = new URLSearchParams();
  if (style) qs.set("redirect_style", style);
  if (scope) qs.set("scope", scope);
  const q = qs.toString();
  return `${API_URL}/api/oauth/login${q ? `?${q}` : ""}`;
}

export function oauthSetupUrl() {
  return `${API_URL}/api/oauth/setup`;
}

export async function connectWithToken(accessToken: string): Promise<Account> {
  return api<Account>("/api/accounts/connect-token", {
    method: "POST",
    body: JSON.stringify({ access_token: accessToken }),
  });
}

export async function exchangeOAuthCode(code: string, redirectUri?: string): Promise<Account> {
  return api<Account>("/api/oauth/exchange-code", {
    method: "POST",
    body: JSON.stringify({ code, redirect_uri: redirectUri }),
  });
}

export async function uploadMedia(
  file: File,
  accountId?: string
): Promise<{ id: string; public_url?: string; filename: string }> {
  const form = new FormData();
  form.append("file", file);
  const qs = accountId ? `?account_id=${accountId}` : "";
  const res = await fetch(`${API_URL}/api/media/upload${qs}`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

export type Account = {
  id: string;
  username: string;
  threads_user_id: string;
  token_expires_at: string | null;
  persona_config: Record<string, unknown>;
  created_at: string;
};

export type Topic = {
  id: string;
  title: string;
  source_url: string;
  source_name: string;
  summary: string;
  ai_score: number | null;
  ai_reason: string;
  status: string;
  published_at: string | null;
  fetched_at: string;
  created_at: string;
};

export type TopicStats = {
  total: number;
  by_status: Record<string, number>;
  today_only: boolean;
  sources: { name: string; type: string }[];
};

export type ScrapeResult = {
  task_id: string;
  message: string;
  new_topics?: number;
  scanned?: number;
  skipped_stale?: number;
  skipped_non_tech?: number;
  skipped_duplicate?: number;
  skipped_auth?: number;
  purged_stale?: number;
  source_errors?: number;
  sources_checked?: number;
  by_source?: Record<string, number>;
};

export type PostDraft = {
  id: string;
  topic_id: string | null;
  account_id: string | null;
  content: string;
  media_refs: string[];
  media_type: string;
  image_prompt: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type ScheduledPost = {
  id: string;
  draft_id: string;
  account_id: string;
  scheduled_at: string;
  status: string;
  published_at: string | null;
  threads_media_id: string | null;
  container_id: string | null;
  publish_result: string;
  retry_count: number;
  created_at: string;
  draft?: PostDraft;
};
