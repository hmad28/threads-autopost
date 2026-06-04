"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type AISettings = {
  ai_base_url: string;
  ai_api_key: string;
  ai_model: string;
};

type AppSettings = {
  media_public_base_url: string;
  meta_app_id: string;
  meta_redirect_uri: string;
  web_url: string;
};

export default function SettingsPage() {
  const [ai, setAi] = useState<AISettings>({
    ai_base_url: "",
    ai_api_key: "",
    ai_model: "",
  });
  const [app, setApp] = useState<AppSettings>({
    media_public_base_url: "",
    meta_app_id: "",
    meta_redirect_uri: "",
    web_url: "",
  });
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api<AISettings>("/api/settings/ai"),
      api<AppSettings>("/api/settings/app"),
    ])
      .then(([a, s]) => {
        setAi(a);
        setApp(s);
      })
      .catch((e) => setError(e.message));
  }, []);

  async function saveAi(e: React.FormEvent) {
    e.preventDefault();
    await api("/api/settings/ai", { method: "PUT", body: JSON.stringify(ai) });
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  async function saveApp(e: React.FormEvent) {
    e.preventDefault();
    await api("/api/settings/app", {
      method: "PUT",
      body: JSON.stringify({ media_public_base_url: app.media_public_base_url }),
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold">Settings</h1>
        <p className="text-sm text-zinc-400">
          Configure local AI and media tunnel for Threads publishing
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-800/50 bg-red-950/30 px-4 py-3 text-sm text-red-200">
          {error}
        </div>
      )}

      {saved && (
        <div className="rounded-lg border border-emerald-800/50 bg-emerald-950/30 px-4 py-3 text-sm text-emerald-200">
          Settings saved.
        </div>
      )}

      <form onSubmit={saveAi} className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-900/40 p-5">
        <h2 className="font-medium">Local AI (OpenAI-compatible)</h2>
        <div>
          <label className="text-xs text-zinc-400">Base URL</label>
          <input
            value={ai.ai_base_url}
            onChange={(e) => setAi({ ...ai, ai_base_url: e.target.value })}
            placeholder="http://localhost:11434/v1"
            className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="text-xs text-zinc-400">API Key</label>
          <input
            value={ai.ai_api_key}
            onChange={(e) => setAi({ ...ai, ai_api_key: e.target.value })}
            className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="text-xs text-zinc-400">Model</label>
          <input
            value={ai.ai_model}
            onChange={(e) => setAi({ ...ai, ai_model: e.target.value })}
            placeholder="llama3.2"
            className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-200"
        >
          Save AI Settings
        </button>
      </form>

      <form onSubmit={saveApp} className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-900/40 p-5">
        <h2 className="font-medium">Media & Meta</h2>
        <div>
          <label className="text-xs text-zinc-400">Media Public Base URL (tunnel)</label>
          <input
            value={app.media_public_base_url}
            onChange={(e) => setApp({ ...app, media_public_base_url: e.target.value })}
            placeholder="https://your-tunnel.trycloudflare.com"
            className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
          />
          <p className="mt-1 text-xs text-zinc-500">
            Required for image/carousel posts. Point to this API so Threads can fetch media.
          </p>
        </div>
        <div className="rounded-lg bg-zinc-950 p-3 text-xs text-zinc-400">
          <p>Meta App ID: {app.meta_app_id || "(set META_APP_ID in .env)"}</p>
          <p className="mt-1">OAuth Redirect: {app.meta_redirect_uri}</p>
          <p className="mt-1">Web URL: {app.web_url}</p>
        </div>
        <button
          type="submit"
          className="rounded-lg border border-zinc-700 px-4 py-2 text-sm hover:bg-zinc-800"
        >
          Save App Settings
        </button>
      </form>

      <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-5 text-sm text-zinc-400">
        <h2 className="font-medium text-white">Tunnel setup (Cloudflare)</h2>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-zinc-950 p-3 text-xs">
{`# Install cloudflared, then:
cloudflared tunnel --url http://localhost:8787

# Copy the https URL and paste as Media Public Base URL above.
# Threads will fetch: {tunnel}/api/media/{media_id}`}
        </pre>
      </div>
    </div>
  );
}
