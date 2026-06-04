"use client";

import { useEffect, useState } from "react";
import { Account, ScheduledPost, api } from "@/lib/api";

async function fetchQueueData() {
  const [queue, accs] = await Promise.all([
    api<ScheduledPost[]>("/api/schedule"),
    api<Account[]>("/api/accounts"),
  ]);
  return {
    queue,
    accountMap: Object.fromEntries(accs.map((a) => [a.id, a])),
  };
}

export default function QueuePage() {
  const [posts, setPosts] = useState<ScheduledPost[]>([]);
  const [accounts, setAccounts] = useState<Record<string, Account>>({});
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const { queue, accountMap } = await fetchQueueData();
      setPosts(queue);
      setAccounts(accountMap);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function refreshQueue() {
      const { queue, accountMap } = await fetchQueueData();
      if (cancelled) return;
      setPosts(queue);
      setAccounts(accountMap);
      setLoading(false);
    }

    void refreshQueue();
    const interval = setInterval(() => {
      void refreshQueue();
    }, 30000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  async function cancel(id: string) {
    await api(`/api/schedule/${id}`, { method: "DELETE" });
    load();
  }

  async function retry(id: string) {
    await api(`/api/schedule/${id}/retry`, { method: "POST" });
    alert("Retry queued");
    load();
  }

  const grouped = posts.reduce<Record<string, ScheduledPost[]>>((acc, post) => {
    const day = new Date(post.scheduled_at).toLocaleDateString();
    acc[day] = acc[day] || [];
    acc[day].push(post);
    return acc;
  }, {});

  const statusColor: Record<string, string> = {
    pending: "text-amber-300 bg-amber-950",
    processing: "text-sky-300 bg-sky-950",
    published: "text-emerald-300 bg-emerald-950",
    failed: "text-red-300 bg-red-950",
    cancelled: "text-zinc-400 bg-zinc-800",
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Queue & Calendar</h1>
        <p className="text-sm text-zinc-400">
          Scheduled posts grouped by day. Celery Beat publishes due items every minute.
        </p>
      </div>

      {loading ? (
        <p className="text-zinc-400">Loading...</p>
      ) : posts.length === 0 ? (
        <p className="text-zinc-400">No scheduled posts yet.</p>
      ) : (
        <div className="space-y-8">
          {Object.entries(grouped)
            .sort(([a], [b]) => new Date(a).getTime() - new Date(b).getTime())
            .map(([day, dayPosts]) => (
              <section key={day}>
                <h2 className="mb-3 text-sm font-medium text-zinc-400">{day}</h2>
                <div className="space-y-3">
                  {dayPosts
                    .sort(
                      (a, b) =>
                        new Date(a.scheduled_at).getTime() -
                        new Date(b.scheduled_at).getTime()
                    )
                    .map((post) => (
                      <div
                        key={post.id}
                        className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <span
                                className={`rounded px-2 py-0.5 text-xs ${statusColor[post.status] || "bg-zinc-800"}`}
                              >
                                {post.status}
                              </span>
                              <span className="text-xs text-zinc-500">
                                {new Date(post.scheduled_at).toLocaleTimeString()}
                              </span>
                              <span className="text-xs text-zinc-500">
                                @{accounts[post.account_id]?.username || post.account_id.slice(0, 8)}
                              </span>
                            </div>
                            <p className="mt-2 text-sm text-white">
                              {post.draft?.content || "(no draft content)"}
                            </p>
                            {post.publish_result && post.status === "failed" && (
                              <p className="mt-1 text-xs text-red-400">{post.publish_result}</p>
                            )}
                            {post.threads_media_id && (
                              <p className="mt-1 text-xs text-emerald-400">
                                Published: {post.threads_media_id}
                              </p>
                            )}
                          </div>
                          <div className="flex gap-2">
                            {post.status === "failed" && (
                              <button
                                onClick={() => retry(post.id)}
                                className="rounded-md border border-zinc-700 px-3 py-1 text-xs hover:bg-zinc-800"
                              >
                                Retry
                              </button>
                            )}
                            {post.status === "pending" && (
                              <button
                                onClick={() => cancel(post.id)}
                                className="rounded-md border border-red-900 px-3 py-1 text-xs text-red-300 hover:bg-red-950"
                              >
                                Cancel
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    ))}
                </div>
              </section>
            ))}
        </div>
      )}
    </div>
  );
}
