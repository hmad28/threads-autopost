import Link from "next/link";
import { api, Account, Topic, ScheduledPost } from "@/lib/api";

async function getStats() {
  try {
    const [accounts, topics, queue] = await Promise.all([
      api<Account[]>("/api/accounts"),
      api<Topic[]>("/api/topics?status=new"),
      api<ScheduledPost[]>("/api/schedule"),
    ]);
    const pending = queue.filter((q) => q.status === "pending").length;
    const shortlisted = topics.filter((t) => t.status === "shortlisted").length;
    return {
      accounts: accounts.length,
      newTopics: topics.length,
      shortlisted,
      pending,
      ok: true,
    };
  } catch {
    return { accounts: 0, newTopics: 0, shortlisted: 0, pending: 0, ok: false };
  }
}

export default async function DashboardPage() {
  const stats = await getStats();

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-white">Dashboard</h1>
        <p className="mt-1 text-zinc-400">
          AI topic discovery, review, and scheduled Threads posting — all local.
        </p>
      </div>

      {!stats.ok && (
        <div className="rounded-lg border border-amber-800/50 bg-amber-950/30 px-4 py-3 text-sm text-amber-200">
          API not reachable. Start the backend:{" "}
          <code className="rounded bg-zinc-900 px-1">uvicorn main:app --reload</code> in{" "}
          <code className="rounded bg-zinc-900 px-1">apps/api</code>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Accounts", value: stats.accounts, href: "/accounts" },
          { label: "New Topics", value: stats.newTopics, href: "/topics" },
          { label: "Shortlisted", value: stats.shortlisted, href: "/topics?status=shortlisted" },
          { label: "Queued Posts", value: stats.pending, href: "/queue" },
        ].map((card) => (
          <Link
            key={card.label}
            href={card.href}
            className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-5 transition hover:border-zinc-600"
          >
            <p className="text-sm text-zinc-400">{card.label}</p>
            <p className="mt-1 text-3xl font-semibold text-white">{card.value}</p>
          </Link>
        ))}
      </div>

      <div className="rounded-xl border border-zinc-800 bg-zinc-900/30 p-6">
        <h2 className="font-medium text-white">Quick start</h2>
        <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-zinc-400">
          <li>
            Configure AI & Meta credentials in{" "}
            <Link href="/settings" className="text-sky-400 hover:underline">
              Settings
            </Link>
          </li>
          <li>
            Connect Threads account in{" "}
            <Link href="/accounts" className="text-sky-400 hover:underline">
              Accounts
            </Link>
          </li>
          <li>
            Scrape & rank topics in{" "}
            <Link href="/topics" className="text-sky-400 hover:underline">
              Topics
            </Link>
          </li>
          <li>Pick a topic → generate variants → schedule or post now</li>
        </ol>
      </div>
    </div>
  );
}
