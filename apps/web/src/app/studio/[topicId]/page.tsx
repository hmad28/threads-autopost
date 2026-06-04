"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  Account,
  PostDraft,
  Topic,
  api,
  uploadMedia,
} from "@/lib/api";

async function fetchStudioData(topicId: string) {
  const [topic, drafts, accounts] = await Promise.all([
    api<Topic>(`/api/topics/${topicId}`),
    api<PostDraft[]>(`/api/drafts?topic_id=${topicId}`),
    api<Account[]>("/api/accounts"),
  ]);
  return { topic, drafts, accounts };
}

export default function StudioPage() {
  const params = useParams();
  const topicId = params.topicId as string;
  const [topic, setTopic] = useState<Topic | null>(null);
  const [drafts, setDrafts] = useState<PostDraft[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [accountId, setAccountId] = useState("");
  const [generating, setGenerating] = useState(false);
  const [scheduleAt, setScheduleAt] = useState("");
  const [error, setError] = useState("");

  async function load() {
    try {
      const { topic: nextTopic, drafts: nextDrafts, accounts: nextAccounts } = await fetchStudioData(topicId);
      setTopic(nextTopic);
      setDrafts(nextDrafts);
      setAccounts(nextAccounts);
      setAccountId((current) => current || nextAccounts[0]?.id || "");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Load failed");
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function loadInitial() {
      try {
        const { topic: nextTopic, drafts: nextDrafts, accounts: nextAccounts } = await fetchStudioData(topicId);
        if (cancelled) return;
        setTopic(nextTopic);
        setDrafts(nextDrafts);
        setAccounts(nextAccounts);
        setAccountId((current) => current || nextAccounts[0]?.id || "");
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Load failed");
      }
    }

    void loadInitial();
    return () => {
      cancelled = true;
    };
  }, [topicId]);

  async function generate() {
    setGenerating(true);
    setError("");
    try {
      await api<PostDraft[]>("/api/drafts/generate", {
        method: "POST",
        body: JSON.stringify({
          topic_id: topicId,
          account_id: accountId || null,
          count: 4,
        }),
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Generation failed");
    } finally {
      setGenerating(false);
    }
  }

  async function updateDraft(id: string, content: string) {
    await api(`/api/drafts/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ content }),
    });
    load();
  }

  async function approveDraft(id: string) {
    await api(`/api/drafts/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "approved", account_id: accountId }),
    });
    load();
  }

  async function attachMedia(draftId: string, file: File) {
    const uploaded = await uploadMedia(file, accountId || undefined);
    const draft = drafts.find((d) => d.id === draftId);
    if (!draft) return;
    const refs = [...(draft.media_refs || []), uploaded.id];
    const mediaType = refs.length >= 2 ? "CAROUSEL" : "IMAGE";
    await api(`/api/drafts/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify({ media_refs: refs, media_type: mediaType }),
    });
    load();
  }

  async function publishNow(draftId: string) {
    if (!accountId) {
      alert("Select an account first");
      return;
    }
    await api("/api/drafts/publish-now", {
      method: "POST",
      body: JSON.stringify({ draft_id: draftId, account_id: accountId }),
    });
    alert("Publish job queued");
    load();
  }

  async function scheduleDraft(draftId: string) {
    if (!accountId) {
      alert("Select an account first");
      return;
    }
    const when = scheduleAt ? new Date(scheduleAt).toISOString() : new Date().toISOString();
    await api("/api/schedule", {
      method: "POST",
      body: JSON.stringify({
        draft_id: draftId,
        account_id: accountId,
        scheduled_at: when,
      }),
    });
    alert("Scheduled");
    load();
  }

  if (!topic) {
    return <p className="text-zinc-400">{error || "Loading topic..."}</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <Link href="/topics" className="text-sm text-sky-400 hover:underline">
          ← Back to topics
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">{topic.title}</h1>
        <p className="mt-1 text-sm text-zinc-400">{topic.summary?.slice(0, 200)}</p>
      </div>

      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
        <div>
          <label className="text-xs text-zinc-400">Target account</label>
          <select
            value={accountId}
            onChange={(e) => setAccountId(e.target.value)}
            className="mt-1 block rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
          >
            <option value="">Select account</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                @{a.username}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs text-zinc-400">Schedule at (optional)</label>
          <input
            type="datetime-local"
            value={scheduleAt}
            onChange={(e) => setScheduleAt(e.target.value)}
            className="mt-1 block rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
          />
        </div>
        <button
          onClick={generate}
          disabled={generating}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm text-white hover:bg-sky-500 disabled:opacity-50"
        >
          {generating ? "Generating..." : "Generate 4 Variants"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-800/50 bg-red-950/30 px-4 py-3 text-sm text-red-200">
          {error}
        </div>
      )}

      {drafts.length === 0 ? (
        <p className="text-zinc-400">No drafts yet. Generate variants to start.</p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {drafts.map((draft) => (
            <div
              key={draft.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4"
            >
              <div className="mb-2 flex items-center justify-between">
                <span className="rounded bg-zinc-800 px-2 py-0.5 text-xs text-zinc-400">
                  {draft.status} · {draft.media_type}
                </span>
                <span className="text-xs text-zinc-500">{draft.content.length}/500</span>
              </div>
              <textarea
                defaultValue={draft.content}
                onBlur={(e) => {
                  if (e.target.value !== draft.content) {
                    updateDraft(draft.id, e.target.value);
                  }
                }}
                rows={5}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 text-sm"
              />
              {draft.image_prompt && (
                <p className="mt-2 text-xs text-zinc-500">
                  Image idea: {draft.image_prompt}
                </p>
              )}
              {draft.media_refs?.length > 0 && (
                <p className="mt-1 text-xs text-zinc-400">
                  Media: {draft.media_refs.join(", ")}
                </p>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                <label className="cursor-pointer rounded-md border border-zinc-700 px-3 py-1 text-xs hover:bg-zinc-800">
                  Add Image
                  <input
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) attachMedia(draft.id, f);
                    }}
                  />
                </label>
                <button
                  onClick={() => approveDraft(draft.id)}
                  className="rounded-md border border-zinc-700 px-3 py-1 text-xs hover:bg-zinc-800"
                >
                  Approve
                </button>
                <button
                  onClick={() => scheduleDraft(draft.id)}
                  className="rounded-md border border-zinc-700 px-3 py-1 text-xs hover:bg-zinc-800"
                >
                  Schedule
                </button>
                <button
                  onClick={() => publishNow(draft.id)}
                  className="rounded-md bg-white px-3 py-1 text-xs font-medium text-zinc-900 hover:bg-zinc-200"
                >
                  Post Now
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
