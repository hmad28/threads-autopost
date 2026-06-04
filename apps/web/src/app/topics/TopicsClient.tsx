"use client";



import Link from "next/link";

import { useCallback, useEffect, useState } from "react";

import { useSearchParams } from "next/navigation";

import { ScrapeResult, Topic, TopicStats, api } from "@/lib/api";



const STATUS_FILTERS = [

  { id: "", label: "Semua aktif" },

  { id: "new", label: "Baru" },

  { id: "shortlisted", label: "Shortlist" },

  { id: "used", label: "Sudah dipakai" },

  { id: "rejected", label: "Ditolak" },

] as const;



const STATUS_LABEL: Record<string, string> = {

  new: "Baru",

  shortlisted: "Shortlist",

  rejected: "Ditolak",

  used: "Dipakai",

};



const STATUS_STYLE: Record<string, string> = {

  new: "bg-sky-500/15 text-sky-300 ring-sky-500/30",

  shortlisted: "bg-amber-500/15 text-amber-200 ring-amber-500/30",

  rejected: "bg-zinc-500/15 text-zinc-400 ring-zinc-500/30",

  used: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",

};



function formatTopicDate(iso: string | null) {

  if (!iso) return "—";

  const normalized = /[zZ]|[+-]\d{2}:\d{2}$/.test(iso) ? iso : `${iso}Z`;

  return new Date(normalized).toLocaleString("id-ID", {

    timeZone: "Asia/Jakarta",

    weekday: "short",

    day: "numeric",

    month: "short",

    hour: "2-digit",

    minute: "2-digit",

  });

}



function scoreColor(score: number) {

  if (score >= 8) return "from-emerald-500 to-teal-400";

  if (score >= 6) return "from-sky-500 to-cyan-400";

  if (score >= 4) return "from-amber-500 to-orange-400";

  return "from-zinc-500 to-zinc-400";

}



function sourceDomain(url: string) {

  try {

    return new URL(url).hostname.replace(/^www\./, "");

  } catch {

    return url;

  }

}

async function fetchTopicsData(status: string, todayOnly: boolean) {
  const params = new URLSearchParams();

  if (status) params.set("status", status);

  params.set("today_only", todayOnly ? "true" : "false");

  const qs = params.toString();

  const topicList = await api<Topic[]>(`/api/topics?${qs}`);

  let topicStats: TopicStats | null = null;
  try {
    topicStats = await api<TopicStats>(`/api/topics/stats?today_only=${todayOnly}`);
  } catch {
    const byStatus: Record<string, number> = {};
    for (const topic of topicList) {
      byStatus[topic.status] = (byStatus[topic.status] ?? 0) + 1;
    }
    topicStats = {
      total: topicList.filter((topic) => topic.status !== "rejected").length,
      by_status: byStatus,
      today_only: todayOnly,
      sources: [],
    };
  }

  return { topicList, topicStats };
}



export default function TopicsPage() {

  const searchParams = useSearchParams();

  const initialStatus = searchParams.get("status") || "";

  const [topics, setTopics] = useState<Topic[]>([]);

  const [stats, setStats] = useState<TopicStats | null>(null);

  const [status, setStatus] = useState(initialStatus);

  const [todayOnly, setTodayOnly] = useState(true);

  const [loading, setLoading] = useState(true);

  const [busy, setBusy] = useState("");

  const [scrapeResult, setScrapeResult] = useState<ScrapeResult | null>(null);



  const load = useCallback(async () => {

    setLoading(true);

    try {

      const { topicList, topicStats } = await fetchTopicsData(status, todayOnly);

      setTopics(topicList);

      setStats(topicStats);

    } finally {

      setLoading(false);

    }

  }, [status, todayOnly]);



  useEffect(() => {

    let cancelled = false;

    async function loadInitial() {
      try {
        const { topicList, topicStats } = await fetchTopicsData(status, todayOnly);
        if (cancelled) return;
        setTopics(topicList);
        setStats(topicStats);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadInitial();

    return () => {
      cancelled = true;
    };

  }, [status, todayOnly]);



  async function setTopicStatus(id: string, newStatus: string) {

    await api(`/api/topics/${id}/status`, {

      method: "PATCH",

      body: JSON.stringify({ status: newStatus }),

    });

    load();

  }



  async function triggerScrape() {

    setBusy("scrape");

    setScrapeResult(null);

    try {

      const result = await api<ScrapeResult>("/api/topics/scrape", { method: "POST" });

      setScrapeResult(result);

      await load();

    } finally {

      setBusy("");

    }

  }



  async function triggerRank() {

    setBusy("rank");

    try {

      await api("/api/topics/rank", { method: "POST" });

      setTimeout(load, 2500);

    } finally {

      setBusy("");

    }

  }



  return (

    <div className="mx-auto max-w-5xl space-y-8 pb-12">

      {/* Header */}

      <div className="relative overflow-hidden rounded-2xl border border-zinc-800 bg-gradient-to-br from-zinc-900 via-zinc-900 to-sky-950/40 p-6 sm:p-8">

        <div className="absolute -right-8 -top-8 h-40 w-40 rounded-full bg-sky-500/10 blur-3xl" />

        <div className="relative flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">

          <div className="space-y-2">

            <p className="text-xs font-medium uppercase tracking-widest text-sky-400/90">

              Discovery

            </p>

            <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">

              Topic Inbox

            </h1>

            <p className="max-w-xl text-sm leading-relaxed text-zinc-400">

              Kurasi sumber resmi (OpenAI, Anthropic, Google, GitHub, Vercel, dll.) — AI, programming, tools, cybersecurity, hari ini (WIB).

            </p>

          </div>

          <div className="flex shrink-0 flex-wrap gap-2">

            <button

              disabled={!!busy}

              onClick={triggerScrape}

              className="rounded-xl bg-white px-4 py-2.5 text-sm font-medium text-zinc-900 shadow-lg shadow-white/5 transition hover:bg-zinc-100 disabled:opacity-50"

            >

              {busy === "scrape" ? "Scraping…" : "Scrape Now"}

            </button>

            <button

              disabled={!!busy}

              onClick={triggerRank}

              className="rounded-xl border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 text-sm font-medium text-sky-200 transition hover:bg-sky-500/20 disabled:opacity-50"

            >

              {busy === "rank" ? "Ranking…" : "AI Rank"}

            </button>

          </div>

        </div>



        {/* Workflow */}

        <div className="relative mt-6 grid gap-3 sm:grid-cols-3">

          {[

            { step: "1", title: "Scrape", desc: "Ambil berita & repo GitHub hari ini" },

            { step: "2", title: "Rank", desc: "AI sortir relevansi tech" },

            { step: "3", title: "Studio", desc: "Generate post Bahasa Indonesia" },

          ].map((s) => (

            <div

              key={s.step}

              className="flex items-start gap-3 rounded-xl border border-zinc-800/80 bg-zinc-950/40 px-4 py-3"

            >

              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-zinc-800 text-xs font-bold text-zinc-300">

                {s.step}

              </span>

              <div>

                <p className="text-sm font-medium text-zinc-200">{s.title}</p>

                <p className="text-xs text-zinc-500">{s.desc}</p>

              </div>

            </div>

          ))}

        </div>

      </div>



      {/* Scrape feedback */}

      {scrapeResult && (

        <div

          className={`rounded-xl border px-4 py-3 text-sm ${

            (scrapeResult.new_topics ?? 0) > 0

              ? "border-emerald-800/50 bg-emerald-950/30 text-emerald-100"

              : "border-amber-800/50 bg-amber-950/25 text-amber-100"

          }`}

        >

          <p className="font-medium">

            {(scrapeResult.new_topics ?? 0) > 0

              ? `+${scrapeResult.new_topics} topik baru ditambahkan`

              : "Tidak ada topik baru hari ini"}

          </p>

          <p className="mt-1 text-xs opacity-80">

            Discan: {scrapeResult.scanned ?? 0} · Lewati (bukan hari ini):{" "}

            {scrapeResult.skipped_stale ?? 0} · Off-topic: {scrapeResult.skipped_non_tech ?? 0} · Duplikat:{" "}
            {scrapeResult.skipped_duplicate ?? 0}

            {(scrapeResult.purged_stale ?? 0) > 0 &&
              ` · Dihapus (bukan hari ini): ${scrapeResult.purged_stale}`}

            {(scrapeResult.skipped_auth ?? 0) > 0 &&
              ` · Butuh token: ${scrapeResult.skipped_auth}`}

            {(scrapeResult.source_errors ?? 0) > 0 &&

              ` · Error sumber: ${scrapeResult.source_errors}`}

          </p>

          {scrapeResult.by_source && Object.keys(scrapeResult.by_source).length > 0 && (

            <p className="mt-2 text-xs opacity-90">

              Dari:{" "}

              {Object.entries(scrapeResult.by_source)

                .map(([k, v]) => `${k} (${v})`)

                .join(" · ")}

            </p>

          )}

          {(scrapeResult.new_topics ?? 0) === 0 && (

            <p className="mt-2 text-xs opacity-75">

              Normal kalau belum ada artikel/repo dipublish hari ini. Coba lagi nanti atau matikan

              filter &quot;Hari ini&quot; untuk lihat arsip.

            </p>

          )}

        </div>

      )}



      {/* Stats + filters */}

      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">

        <div className="flex flex-wrap gap-2">

          {stats && (

            <>

              <span className="rounded-full bg-zinc-800 px-3 py-1 text-xs text-zinc-300">

                {stats.total} topik{todayOnly ? " hari ini" : ""}

              </span>

              <span className="rounded-full bg-zinc-800/60 px-3 py-1 text-xs text-zinc-500">

                {stats.sources.length} sumber aktif

              </span>

            </>

          )}

        </div>

        <div className="flex flex-wrap items-center gap-2">

          <button

            onClick={() => setTodayOnly((v) => !v)}

            className={`rounded-full px-3 py-1.5 text-xs font-medium ring-1 ring-inset transition ${

              todayOnly

                ? "bg-emerald-500/15 text-emerald-200 ring-emerald-500/40"

                : "bg-zinc-900 text-zinc-400 ring-zinc-700 hover:text-zinc-200"

            }`}

          >

            {todayOnly ? "📅 Hari ini (WIB)" : "📚 Semua tanggal"}

          </button>

          {STATUS_FILTERS.map((s) => (

            <button

              key={s.id || "all"}

              onClick={() => setStatus(s.id)}

              className={`rounded-full px-3 py-1.5 text-xs transition ${

                status === s.id

                  ? "bg-zinc-100 font-medium text-zinc-900"

                  : "text-zinc-500 ring-1 ring-zinc-800 hover:text-zinc-300"

              }`}

            >

              {s.label}

              {stats && s.id && stats.by_status[s.id] != null && (

                <span className="ml-1 opacity-60">({stats.by_status[s.id]})</span>

              )}

            </button>

          ))}

        </div>

      </div>



      {/* Sources */}

      {stats && stats.sources.length > 0 && (

        <div className="flex flex-wrap gap-1.5">

          {stats.sources.map((s) => (

            <span

              key={s.name}

              className="rounded-md border border-zinc-800/80 bg-zinc-900/50 px-2 py-0.5 text-[10px] uppercase tracking-wide text-zinc-500"

              title={s.type}

            >

              {s.name}

            </span>

          ))}

        </div>

      )}



      {/* Topic list */}

      {loading ? (

        <div className="space-y-3">

          {[1, 2, 3].map((i) => (

            <div

              key={i}

              className="h-28 animate-pulse rounded-2xl border border-zinc-800/50 bg-zinc-900/30"

            />

          ))}

        </div>

      ) : topics.length === 0 ? (

        <div className="rounded-2xl border border-dashed border-zinc-800 bg-zinc-900/20 px-6 py-16 text-center">

          <p className="text-lg font-medium text-zinc-300">Inbox kosong</p>

          <p className="mx-auto mt-2 max-w-md text-sm text-zinc-500">

            {todayOnly

              ? "Belum ada topik tech yang dipublish hari ini. Klik Scrape Now — kalau masih 0, artinya memang belum ada rilis baru (coba lagi siang/sore)."

              : "Belum ada topik. Jalankan Scrape Now untuk mulai."}

          </p>

          <button

            onClick={triggerScrape}

            disabled={!!busy}

            className="mt-6 rounded-xl bg-white px-5 py-2.5 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50"

          >

            Scrape Now

          </button>

        </div>

      ) : (

        <div className="space-y-3">

          {topics.map((topic) => (

            <article

              key={topic.id}

              className="group rounded-2xl border border-zinc-800/80 bg-zinc-900/30 p-5 transition hover:border-zinc-700 hover:bg-zinc-900/50"

            >

              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">

                <div className="min-w-0 flex-1 space-y-2">

                  <div className="flex flex-wrap items-center gap-2">

                    {topic.ai_score != null && (

                      <span

                        className={`inline-flex items-center gap-1 rounded-lg bg-gradient-to-r ${scoreColor(topic.ai_score)} px-2 py-0.5 text-xs font-bold text-white shadow-sm`}

                      >

                        {topic.ai_score.toFixed(1)}

                      </span>

                    )}

                    <span

                      className={`rounded-md px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide ring-1 ring-inset ${STATUS_STYLE[topic.status] ?? STATUS_STYLE.new}`}

                    >

                      {STATUS_LABEL[topic.status] ?? topic.status}

                    </span>

                    {(topic.source_name || topic.source_url) && (

                      <span className="text-[10px] font-medium uppercase tracking-wide text-zinc-500">

                        {topic.source_name || sourceDomain(topic.source_url)}

                      </span>

                    )}

                  </div>



                  <h3 className="text-base font-medium leading-snug text-white group-hover:text-sky-100">

                    {topic.title}

                  </h3>



                  {topic.ai_reason && (

                    <p className="text-sm text-sky-200/70">{topic.ai_reason}</p>

                  )}



                  {topic.summary && (

                    <p className="line-clamp-2 text-sm leading-relaxed text-zinc-500">

                      {topic.summary.replace(/<[^>]+>/g, " ")}

                    </p>

                  )}



                  <div className="flex flex-wrap items-center gap-3 pt-1 text-xs text-zinc-500">

                    <span>

                      {topic.source_name === "GitHub" ? (
                        <>
                          Trending ·{" "}
                          <time className="text-zinc-400">
                            {formatTopicDate(topic.published_at)} WIB
                          </time>
                        </>
                      ) : (
                        <>
                          Dipublish{" "}
                          <time className="text-zinc-400">
                            {formatTopicDate(topic.published_at)} WIB
                          </time>
                        </>
                      )}

                    </span>

                    <a

                      href={topic.source_url}

                      target="_blank"

                      rel="noreferrer"

                      className="text-sky-400/90 hover:text-sky-300 hover:underline"

                    >

                      {sourceDomain(topic.source_url)} ↗

                    </a>

                  </div>

                </div>



                <div className="flex shrink-0 flex-row gap-2 sm:flex-col">

                  <Link

                    href={`/studio/${topic.id}`}

                    className="rounded-lg bg-white px-4 py-2 text-center text-xs font-semibold text-zinc-900 hover:bg-zinc-100"

                  >

                    Studio →

                  </Link>

                  {topic.status !== "shortlisted" && (

                    <button

                      onClick={() => setTopicStatus(topic.id, "shortlisted")}

                      className="rounded-lg border border-zinc-700 px-3 py-2 text-xs text-zinc-300 hover:bg-zinc-800"

                    >

                      Shortlist

                    </button>

                  )}

                  {topic.status !== "rejected" && (

                    <button

                      onClick={() => setTopicStatus(topic.id, "rejected")}

                      className="rounded-lg px-3 py-2 text-xs text-zinc-500 hover:bg-zinc-800 hover:text-zinc-400"

                    >

                      Tolak

                    </button>

                  )}

                </div>

              </div>

            </article>

          ))}

        </div>

      )}

    </div>

  );

}


