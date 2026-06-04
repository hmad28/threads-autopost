"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Account, api, connectWithToken, exchangeOAuthCode, oauthLoginUrl, oauthSetupUrl } from "@/lib/api";

async function fetchAccountsData() {
  return Promise.all([
    api<Account[]>("/api/accounts"),
    api<{
      scopes?: string;
      has_keyword_search_scope?: boolean;
      login_url_with_search?: string;
    }>("/api/oauth/config").catch(() => null),
  ]);
}

export default function AccountsPage() {
  const searchParams = useSearchParams();
  const connected = searchParams.get("connected");
  const oauthError = searchParams.get("oauth_error");
  const oauthDetail = searchParams.get("detail");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [personaJson, setPersonaJson] = useState("");
  const [manualToken, setManualToken] = useState("");
  const [manualCode, setManualCode] = useState("");
  const [manualBusy, setManualBusy] = useState(false);
  const [oauthConfig, setOauthConfig] = useState<{
    scopes?: string;
    has_keyword_search_scope?: boolean;
    login_url_with_search?: string;
  } | null>(null);

  async function load() {
    try {
      const [accs, cfg] = await fetchAccountsData();
      setAccounts(accs);
      setOauthConfig(cfg);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function loadInitial() {
      try {
        const [accs, cfg] = await fetchAccountsData();
        if (cancelled) return;
        setAccounts(accs);
        setOauthConfig(cfg);
        setError("");
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Failed to load");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadInitial();
    return () => {
      cancelled = true;
    };
  }, []);

  async function remove(id: string) {
    if (!confirm("Remove this account?")) return;
    await api(`/api/accounts/${id}`, { method: "DELETE" });
    load();
  }

  async function refreshToken(id: string) {
    await api(`/api/accounts/${id}/refresh-token`, { method: "POST" });
    load();
  }

  async function savePersona(id: string) {
    try {
      const persona = JSON.parse(personaJson);
      await api(`/api/accounts/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ persona_config: persona }),
      });
      setEditingId(null);
      load();
    } catch {
      alert("Invalid JSON for persona config");
    }
  }

  async function connectToken() {
    if (!manualToken.trim()) return;
    setManualBusy(true);
    setError("");
    try {
      await connectWithToken(manualToken.trim());
      setManualToken("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connect failed");
    } finally {
      setManualBusy(false);
    }
  }

  async function submitCode() {
    if (!manualCode.trim()) return;
    setManualBusy(true);
    setError("");
    try {
      await exchangeOAuthCode(manualCode.trim());
      setManualCode("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Code exchange failed");
    } finally {
      setManualBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Accounts</h1>
          <p className="text-sm text-zinc-400">Manage connected Threads accounts</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a
            href={
              oauthConfig?.login_url_with_search ||
              oauthLoginUrl(undefined, "threads_basic,threads_content_publish,threads_keyword_search")
            }
            className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-200"
          >
            Connect Account
          </a>
          <a
            href={oauthLoginUrl("slash")}
            className="rounded-lg border border-zinc-700 px-4 py-2 text-sm hover:bg-zinc-800"
          >
            Connect (slash URI)
          </a>
          <a
            href={oauthSetupUrl()}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg border border-zinc-700 px-4 py-2 text-sm hover:bg-zinc-800"
          >
            OAuth Setup
          </a>
        </div>
      </div>

      {oauthConfig && !oauthConfig.has_keyword_search_scope && (
        <div className="rounded-lg border border-amber-800/50 bg-amber-950/30 px-4 py-3 text-sm text-amber-100">
          OAuth scope <code className="text-amber-50">threads_keyword_search</code> belum aktif di API.
          Tambahkan <code className="text-amber-50">THREADS_SCOPES=threads_basic,threads_content_publish,threads_keyword_search</code> di{" "}
          <code className="text-amber-50">.env</code> lalu restart API.
        </div>
      )}

      {oauthConfig?.has_keyword_search_scope && (
        <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 px-4 py-3 text-xs text-zinc-400">
          OAuth scopes: {oauthConfig.scopes}. Untuk scrape Threads, permission{" "}
          <strong className="text-zinc-300">Keyword Search</strong> juga harus di-enable di Meta Console
          (Use cases → Access Threads API → Permissions), lalu disconnect & connect ulang.
        </div>
      )}

      {oauthError && (
        <div className="rounded-lg border border-red-800/50 bg-red-950/30 px-4 py-3 text-sm text-red-200">
          <p className="font-medium">OAuth failed: {oauthError}</p>
          {oauthDetail && <p className="mt-1 text-xs opacity-80">{decodeURIComponent(oauthDetail)}</p>}
          <p className="mt-2 text-xs text-red-300/80">
            Check: Threads App ID (bukan App ID utama), Threads Tester role, tunnel masih jalan.
            Buka <a href={`${process.env.NEXT_PUBLIC_API_URL}/api/oauth/config`} className="underline" target="_blank" rel="noreferrer">/api/oauth/config</a> untuk checklist.
          </p>
        </div>
      )}

      {connected && (
        <div className="rounded-lg border border-emerald-800/50 bg-emerald-950/30 px-4 py-3 text-sm text-emerald-200">
          Account connected successfully.
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-800/50 bg-red-950/30 px-4 py-3 text-sm text-red-200">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-zinc-400">Loading...</p>
      ) : accounts.length === 0 ? (
        <div className="space-y-4 rounded-xl border border-amber-800/40 bg-amber-950/20 p-5 text-sm text-amber-100">
          <p className="font-medium text-amber-50">Belum ada akun terhubung</p>
          <p className="text-amber-100/90">
            Kalau Meta tampil <strong>Something went wrong</strong>, biasanya bukan dari app kita —
            server-side OAuth sudah OK. Yang sering kurang:
          </p>
          <ol className="list-decimal space-y-2 pl-5 text-amber-100/90">
            <li>
              Meta Console → <strong>App roles</strong> → tambah sebagai{" "}
              <strong>Threads Tester</strong> (bukan cuma Developer)
            </li>
            <li>
              Accept invite di{" "}
              <a
                href="https://www.threads.com/settings/account/website_permissions"
                target="_blank"
                rel="noreferrer"
                className="underline"
              >
                threads.com/settings/account/website_permissions
              </a>{" "}
              (bisa dari browser, tidak harus HP)
            </li>
            <li>
              Redirect URI harus <strong>exact match</strong> — coba tombol{" "}
              <strong>Connect (slash URI)</strong> atau buka <strong>OAuth Setup</strong>
            </li>
            <li>Login Threads saat OAuth = akun yang sama dengan Tester</li>
          </ol>
          <div className="mt-4 space-y-3 rounded-lg border border-zinc-700/60 bg-zinc-950/40 p-4">
            <p className="text-xs font-medium text-zinc-300">Workaround kalau OAuth Meta masih error:</p>
            <div className="space-y-2">
              <label className="text-xs text-zinc-400">Paste access token (dari Graph API Explorer / Access Token Tool)</label>
              <div className="flex flex-wrap gap-2">
                <input
                  value={manualToken}
                  onChange={(e) => setManualToken(e.target.value)}
                  placeholder="THQVJ..."
                  className="min-w-[240px] flex-1 rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 font-mono text-xs"
                />
                <button
                  onClick={connectToken}
                  disabled={manualBusy}
                  className="rounded-md bg-sky-600 px-3 py-2 text-xs text-white hover:bg-sky-500 disabled:opacity-50"
                >
                  Connect with token
                </button>
              </div>
            </div>
            <div className="space-y-2">
              <label className="text-xs text-zinc-400">Atau paste OAuth code dari URL callback (?code=...)</label>
              <div className="flex flex-wrap gap-2">
                <input
                  value={manualCode}
                  onChange={(e) => setManualCode(e.target.value)}
                  placeholder="AQBx-hBsH3..."
                  className="min-w-[240px] flex-1 rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 font-mono text-xs"
                />
                <button
                  onClick={submitCode}
                  disabled={manualBusy}
                  className="rounded-md border border-zinc-600 px-3 py-2 text-xs hover:bg-zinc-800 disabled:opacity-50"
                >
                  Exchange code
                </button>
              </div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2 pt-1">
            <a
              href={`${process.env.NEXT_PUBLIC_API_URL}/api/oauth/diagnose`}
              target="_blank"
              rel="noreferrer"
              className="rounded-md border border-amber-700/60 px-3 py-1.5 text-xs hover:bg-amber-900/40"
            >
              Cek diagnose OAuth
            </a>
            <a
              href={`${process.env.NEXT_PUBLIC_API_URL}/api/oauth/config`}
              target="_blank"
              rel="noreferrer"
              className="rounded-md border border-amber-700/60 px-3 py-1.5 text-xs hover:bg-amber-900/40"
            >
              Lihat config OAuth
            </a>
            <a
              href={`${process.env.NEXT_PUBLIC_API_URL}/api/oauth/login?scope=threads_basic`}
              className="rounded-md border border-amber-700/60 px-3 py-1.5 text-xs hover:bg-amber-900/40"
            >
              Coba connect (basic scope saja)
            </a>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {accounts.map((acc) => (
            <div
              key={acc.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-5"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-medium text-white">@{acc.username || "unknown"}</p>
                  <p className="text-xs text-zinc-500">ID: {acc.threads_user_id}</p>
                  {acc.token_expires_at && (
                    <p className="mt-1 text-xs text-zinc-400">
                      Token expires: {new Date(acc.token_expires_at).toLocaleDateString()}
                    </p>
                  )}
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => refreshToken(acc.id)}
                    className="rounded-md border border-zinc-700 px-3 py-1 text-xs hover:bg-zinc-800"
                  >
                    Refresh Token
                  </button>
                  <button
                    onClick={() => {
                      setEditingId(acc.id);
                      setPersonaJson(JSON.stringify(acc.persona_config, null, 2));
                    }}
                    className="rounded-md border border-zinc-700 px-3 py-1 text-xs hover:bg-zinc-800"
                  >
                    Edit Persona
                  </button>
                  <button
                    onClick={() => remove(acc.id)}
                    className="rounded-md border border-red-900 px-3 py-1 text-xs text-red-300 hover:bg-red-950"
                  >
                    Remove
                  </button>
                </div>
              </div>

              {editingId === acc.id && (
                <div className="mt-4 space-y-2">
                  <label className="text-xs text-zinc-400">Persona config (JSON)</label>
                  <textarea
                    value={personaJson}
                    onChange={(e) => setPersonaJson(e.target.value)}
                    rows={6}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 font-mono text-xs"
                  />
                  <div className="flex gap-2">
                    <button
                      onClick={() => savePersona(acc.id)}
                      className="rounded-md bg-sky-600 px-3 py-1 text-xs text-white hover:bg-sky-500"
                    >
                      Save
                    </button>
                    <button
                      onClick={() => setEditingId(null)}
                      className="rounded-md border border-zinc-700 px-3 py-1 text-xs"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
