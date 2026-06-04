import calendar
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.config import get_settings
from threads_core.crypto import get_cipher
from threads_core.models import Account, ScraperSource, Topic, TopicStatus
from threads_core.services.threads import ThreadsAPIError, ThreadsService

# Official publishers & vendor blogs only — no Reddit/Threads/random orgs
CURATED_SOURCES: list[tuple[str, str, str, str]] = [
    # AI vendors & research
    ("OpenAI Blog", "https://openai.com/blog/rss.xml", "rss", "ai"),
    ("Anthropic News", "https://www.anthropic.com/news/rss", "rss", "ai"),
    ("Google AI Blog", "https://blog.google/technology/ai/rss/", "rss", "ai"),
    ("Microsoft AI Blog", "https://blogs.microsoft.com/ai/feed/", "rss", "ai"),
    ("NVIDIA AI Blog", "https://developer.nvidia.com/blog/feed/", "rss", "ai"),
    ("VentureBeat AI", "https://venturebeat.com/category/ai/feed/", "rss", "ai"),
    ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", "rss", "ai"),
    ("MIT Technology Review AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed", "rss", "ai"),
    # Dev tools, frameworks, infra (official)
    ("GitHub Blog", "https://github.blog/feed/", "rss", "developer"),
    ("Vercel Blog", "https://vercel.com/atom", "rss", "developer"),
    ("Cloudflare Blog", "https://blog.cloudflare.com/rss/", "rss", "developer"),
    ("Docker Blog", "https://www.docker.com/blog/feed/", "rss", "developer"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", "rss", "developer"),
    # Security (official outlets)
    ("Krebs on Security", "https://krebsonsecurity.com/feed/", "rss", "security"),
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews", "rss", "security"),
    # GitHub trending repos (tools & OSS)
    ("GitHub Trending", "github:trending", "github", "github"),
    # Official social — company accounts only
    ("X @OpenAI", "rsshub:twitter/user/OpenAI", "rsshub", "official"),
    ("X @AnthropicAI", "rsshub:twitter/user/AnthropicAI", "rsshub", "official"),
    ("X @GoogleDeepMind", "rsshub:twitter/user/GoogleDeepMind", "rsshub", "official"),
    ("X @nvidia", "rsshub:twitter/user/nvidia", "rsshub", "official"),
    ("X @vercel", "rsshub:twitter/user/vercel", "rsshub", "official"),
    ("LinkedIn OpenAI", "rsshub:linkedin/company/openai/posts", "rsshub", "official"),
    ("LinkedIn Anthropic", "rsshub:linkedin/company/anthropic/posts", "rsshub", "official"),
    ("LinkedIn NVIDIA", "rsshub:linkedin/company/nvidia/posts", "rsshub", "official"),
]

_OFFICIAL_SOURCE_NAMES = {name for name, _, _, _ in CURATED_SOURCES}

_HN_SOURCES: set[str] = set()

_NICHE_FEEDS = _OFFICIAL_SOURCE_NAMES - {"GitHub Trending"}

_NICHE_SUBREDDITS: set[str] = set()

_META_DATE_PATTERNS = (
    re.compile(r'property=["\']article:published_time["\']\s+content=["\']([^"\']+)["\']', re.I),
    re.compile(r'content=["\']([^"\']+)["\']\s+property=["\']article:published_time["\']', re.I),
    re.compile(r'property=["\']og:published_time["\']\s+content=["\']([^"\']+)["\']', re.I),
    re.compile(r'"datePublished"\s*:\s*"([^"]+)"', re.I),
)

_REDDIT_UA = "ThreadsAutopost/1.0 (tech topic fetcher; local)"
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
_reddit_token_cache: tuple[str, float] | None = None

_NON_TECH_PATTERN = re.compile(
    r"(?<![a-z0-9])("
    r"football|soccer|basketball|nba|nfl|mlb|world cup|"
    r"celebrity|kardashian|hollywood|movie review|box office|"
    r"recipe|cooking|diet|weight loss|horoscope|astrology|"
    r"beauty tips|makeup|skincare|fashion week|"
    r"dating|relationship advice|wedding|"
    r"royal family|true crime|murder trial|"
    r"lottery|gambling|casino|"
    r"gift guide|father.?s day|mother.?s day|graduation gift|"
    r"best .{0,20}(202[4-9]|gift|deal|buy)|"
    r"pool cleaner|smart home|earbuds|headphones review|"
    r"onlyfans|viral model|rescued off|"
    r"hot take|unpopular opinion|am i the only|change my mind|"
    r"what do you think|thoughts\?|poll:|who else|rant:"
    r")(?![a-z0-9])",
    re.I,
)

_VAGUE_PATTERN = re.compile(
    r"(?<![a-z0-9])("
    r"check this out|link in bio|follow for|subscribe|"
    r"\bgm\b|good morning|happy (monday|friday)|"
    r"we'?re (excited|thrilled|proud) to announce"
    r")(?![a-z0-9])",
    re.I,
)

_OFFICIAL_DOMAINS = (
    "openai.com",
    "anthropic.com",
    "blog.google",
    "googleblog.com",
    "microsoft.com",
    "nvidia.com",
    "github.com",
    "github.blog",
    "vercel.com",
    "cloudflare.com",
    "docker.com",
    "techcrunch.com",
    "venturebeat.com",
    "technologyreview.com",
    "arstechnica.com",
    "krebsonsecurity.com",
    "thehackernews.com",
    "threads.net",
    "linkedin.com",
    "x.com",
    "twitter.com",
)

_NICHE_KEYWORD_PATTERN = re.compile(
    r"(?<![a-z0-9])("
    # AI / ML
    r"ai\b|artificial intelligence|machine learning|\bml\b|llm|gpt|claude|gemini|openai|anthropic|"
    r"deep learning|neural|transformer|diffusion|copilot|chatbot|\brag\b|fine-?tun|"
    r"inference|prompt engineering|ai agent|langchain|hugging\s*face|mistral|llama|"
    r"vibe coding|vibecoding|"
    # Programming & stack
    r"programming|developer|software engineer|codebase|compiler|runtime|\bapi\b|\bsdk\b|"
    r"open source|github|gitlab|\brepo\b|pull request|devops|ci/?cd|docker|kubernetes|k8s|"
    r"typescript|javascript|python|rust|golang|kotlin|swift|\breact\b|vue|angular|next\.?js|"
    r"node\.?js|django|fastapi|spring boot|framework|library|\bnpm\b|pypi|cargo|"
    r"database|postgres|redis|sql|graphql|microservice|backend|frontend|fullstack|"
    r"system design|tech stack|show hn|side project|"
    r"devtools|dev tool|cli tool|vscode|cursor\b|copilot|"
    r"launch|release notes|changelog|benchmark|"
    # Security
    r"security|cybersecurity|cyber\b|infosec|vulnerability|cve[-\s]?\d|exploit|malware|"
    r"ransomware|phishing|encryption|zero-?day|pentest|breach|patch tuesday|"
    r"threat actor|botnet|ransom|"
    # Infra / chips (dev-relevant)
    r"\bgpu\b|nvidia|cuda|semiconductor|cloud computing|\baws\b|azure|\bgcp\b|vercel|"
    r")(?![a-z0-9])",
    re.I,
)


@dataclass
class ScrapeStats:
    new_topics: int = 0
    scanned: int = 0
    skipped_stale: int = 0
    skipped_non_tech: int = 0
    skipped_duplicate: int = 0
    skipped_auth: int = 0
    source_errors: int = 0
    sources_checked: int = 0
    purged_stale: int = 0
    by_source: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "new_topics": self.new_topics,
            "scanned": self.scanned,
            "skipped_stale": self.skipped_stale,
            "skipped_non_tech": self.skipped_non_tech,
            "skipped_duplicate": self.skipped_duplicate,
            "skipped_auth": self.skipped_auth,
            "source_errors": self.source_errors,
            "sources_checked": self.sources_checked,
            "purged_stale": self.purged_stale,
            "by_source": self.by_source,
        }


def _is_official_url(url: str) -> bool:
    try:
        host = url.split("//", 1)[-1].split("/", 1)[0].lower().removeprefix("www.")
        return any(host == d or host.endswith("." + d) for d in _OFFICIAL_DOMAINS)
    except Exception:
        return False


def is_tech_topic(
    title: str,
    summary: str = "",
    *,
    source_name: str = "",
    source_url: str = "",
) -> bool:
    text = f"{title} {summary}".strip()
    if len(text) < 20:
        return False
    if _NON_TECH_PATTERN.search(text) or _VAGUE_PATTERN.search(text):
        return False

    has_niche = bool(_NICHE_KEYWORD_PATTERN.search(text))
    is_official = source_name in _OFFICIAL_SOURCE_NAMES or _is_official_url(source_url)

    if source_name == GITHUB_SOURCE_NAME or "GitHub Trending" in source_name:
        return has_niche or bool(summary.strip())

    if source_name in _NICHE_FEEDS:
        return has_niche or len(title.strip()) >= 24

    if is_official and has_niche:
        return True

    return False


async def sync_curated_sources(session: AsyncSession) -> None:
    curated_urls = {url for _, url, _, _ in CURATED_SOURCES}
    for name, url, source_type, _ in CURATED_SOURCES:
        result = await session.execute(select(ScraperSource).where(ScraperSource.url == url))
        row = result.scalar_one_or_none()
        if row:
            row.name = name
            row.source_type = source_type
            row.enabled = True
        else:
            session.add(
                ScraperSource(name=name, url=url, source_type=source_type, enabled=True)
            )
    result = await session.execute(select(ScraperSource))
    for src in result.scalars():
        if src.url not in curated_urls:
            src.enabled = False


async def seed_default_sources(session: AsyncSession) -> None:
    await sync_curated_sources(session)


def _parse_iso_datetime(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _local_today_bounds(tz_name: str | None = None) -> tuple[datetime, datetime]:
    settings = get_settings()
    tz = ZoneInfo(tz_name or settings.scrape_timezone)
    local_now = datetime.now(tz)
    local_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    local_end = local_start.replace(hour=23, minute=59, second=59, microsecond=999999)
    return (
        local_start.astimezone(timezone.utc),
        local_end.astimezone(timezone.utc),
    )


def _parse_entry_published(entry) -> datetime | None:
    has_published = bool(getattr(entry, "published", None) or getattr(entry, "pubDate", None))
    if not has_published:
        return None

    parsed = getattr(entry, "published_parsed", None)
    if parsed:
        try:
            return datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            pass
    for raw_field in ("published", "pubDate"):
        raw = getattr(entry, raw_field, None)
        if not raw:
            continue
        try:
            dt = parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            continue
    return None


def _start_of_today_utc(tz_name: str) -> datetime:
    return _local_today_bounds(tz_name)[0]


def _today_date_str() -> str:
    settings = get_settings()
    tz = ZoneInfo(settings.scrape_timezone)
    return datetime.now(tz).strftime("%Y-%m-%d")


def is_published_today(published_at: datetime | None, tz_name: str | None = None) -> bool:
    if published_at is None:
        return False
    settings = get_settings()
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    start, end = _local_today_bounds(tz_name or settings.scrape_timezone)
    return start <= published_at <= end


def topic_today_filter(tz_name: str | None = None) -> datetime:
    settings = get_settings()
    return _local_today_bounds(tz_name or settings.scrape_timezone)[0]


def topic_today_end_filter(tz_name: str | None = None) -> datetime:
    settings = get_settings()
    return _local_today_bounds(tz_name or settings.scrape_timezone)[1]


GITHUB_SOURCE_NAME = "GitHub"
THREADS_SOURCE_NAME = "Threads"


def inbox_date_criterion(today_only: bool = True):
    """Inbox filter: berita hari ini (WIB) + GitHub trending (bebas tanggal)."""
    from sqlalchemy import and_, or_

    from threads_core.models import Topic

    if not today_only:
        return True
    start = topic_today_filter()
    end = topic_today_end_filter()
    return or_(
        Topic.source_name == GITHUB_SOURCE_NAME,
        and_(
            Topic.published_at.isnot(None),
            Topic.published_at >= start,
            Topic.published_at <= end,
        ),
    )


def _trending_since(days: int = 14) -> str:
    settings = get_settings()
    tz = ZoneInfo(settings.scrape_timezone)
    since = datetime.now(tz) - timedelta(days=days)
    return since.strftime("%Y-%m-%d")


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def _extract_article_date_from_html(html: str) -> datetime | None:
    snippet = html[:100000]
    for pattern in _META_DATE_PATTERNS:
        match = pattern.search(snippet)
        if match:
            dt = _parse_iso_datetime(match.group(1))
            if dt:
                return dt
    return None


async def _fetch_page_article_date(client: httpx.AsyncClient, url: str) -> datetime | None:
    if "news.ycombinator.com" in url or "ycombinator.com/item" in url:
        return None
    try:
        resp = await client.get(
            url,
            timeout=5.0,
            follow_redirects=True,
            headers={"User-Agent": _BROWSER_UA},
        )
        if resp.status_code >= 400:
            return None
        return _extract_article_date_from_html(resp.text)
    except Exception:
        return None


async def _resolve_published_at(
    client: httpx.AsyncClient,
    *,
    link: str,
    rss_date: datetime | None,
    source_name: str,
    verify_article_date: bool,
) -> datetime | None:
    if verify_article_date and rss_date and source_name in _HN_SOURCES:
        article_date = await _fetch_page_article_date(client, link)
        if article_date:
            return article_date
    return rss_date


async def _purge_stale_topics(session: AsyncSession) -> int:
    today_start = topic_today_filter()
    today_end = topic_today_end_filter()
    result = await session.execute(
        select(Topic).where(
            Topic.source_name != GITHUB_SOURCE_NAME,
            (
                (Topic.published_at.is_(None))
                | (Topic.published_at < today_start)
                | (Topic.published_at > today_end)
            ),
        )
    )
    stale = list(result.scalars())
    for topic in stale:
        await session.delete(topic)
    return len(stale)


async def fetch_rss_source(
    client: httpx.AsyncClient,
    source: ScraperSource,
    stats: ScrapeStats,
) -> list[dict]:
    response = await client.get(source.url, timeout=15.0, follow_redirects=True)
    response.raise_for_status()
    parsed = feedparser.parse(response.text)
    items: list[dict] = []
    for entry in parsed.entries[:50]:
        stats.scanned += 1
        title = getattr(entry, "title", "").strip()
        link = getattr(entry, "link", "").strip()
        if not title or not link:
            continue
        rss_date = _parse_entry_published(entry)
        published_at = rss_date
        if not is_published_today(published_at):
            stats.skipped_stale += 1
            continue
        summary = _strip_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))[:1000]
        if not is_tech_topic(
            title,
            summary,
            source_name=source.name,
            source_url=link,
        ):
            stats.skipped_non_tech += 1
            continue
        items.append(
            {
                "title": title,
                "source_url": link,
                "summary": summary,
                "published_at": published_at,
                "source_name": source.name,
            }
        )
    return items


async def _reddit_oauth_token(client: httpx.AsyncClient) -> str | None:
    global _reddit_token_cache
    settings = get_settings()
    if not settings.reddit_client_id or not settings.reddit_client_secret:
        return None
    now = datetime.now(timezone.utc).timestamp()
    if _reddit_token_cache and _reddit_token_cache[1] > now + 60:
        return _reddit_token_cache[0]
    try:
        resp = await client.post(
            "https://www.reddit.com/api/v1/access_token",
            data={"grant_type": "client_credentials"},
            auth=(settings.reddit_client_id, settings.reddit_client_secret),
            headers={"User-Agent": _REDDIT_UA},
            timeout=15.0,
        )
        if resp.status_code >= 400:
            return None
        token = resp.json().get("access_token")
        expires = resp.json().get("expires_in", 3600)
        if token:
            _reddit_token_cache = (token, now + expires)
            return token
    except Exception:
        return None
    return None


def _parse_reddit_posts(data: dict, subreddit: str, stats: ScrapeStats, source_name: str) -> list[dict]:
    items: list[dict] = []
    for child in data.get("data", {}).get("children", []):
        stats.scanned += 1
        post = child.get("data", {})
        title = (post.get("title") or "").strip()
        if not title:
            continue
        published_at = datetime.fromtimestamp(post.get("created_utc", 0), tz=timezone.utc)
        if not is_published_today(published_at):
            stats.skipped_stale += 1
            continue
        permalink = post.get("permalink", "")
        link = f"https://www.reddit.com{permalink}" if permalink else post.get("url", "")
        if not link:
            continue
        selftext = _strip_html(post.get("selftext", ""))[:800]
        score = post.get("score", 0)
        comments = post.get("num_comments", 0)
        flair = post.get("link_flair_text") or ""
        summary = selftext or f"r/{subreddit}"
        if flair:
            summary = f"[{flair}] {summary}"
        summary = f"{summary[:900]}\n↑ {score} · 💬 {comments}"[:1000]
        display_title = f"[Reddit] {title}"
        if not is_tech_topic(title, summary, subreddit=subreddit):
            stats.skipped_non_tech += 1
            continue
        items.append(
            {
                "title": display_title[:512],
                "source_url": link,
                "summary": summary,
                "published_at": published_at,
                "source_name": source_name,
            }
        )
    return items


async def fetch_reddit(
    client: httpx.AsyncClient,
    subreddit: str,
    stats: ScrapeStats,
    source_name: str,
) -> list[dict]:
    url = f"https://oauth.reddit.com/r/{subreddit}/new.json?limit=30"
    token = await _reddit_oauth_token(client)
    headers = {"User-Agent": _REDDIT_UA}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    else:
        url = f"https://www.reddit.com/r/{subreddit}/new.json?limit=30"
        headers["User-Agent"] = _BROWSER_UA

    try:
        resp = await client.get(url, headers=headers, timeout=15.0)
        if resp.status_code >= 400:
            stats.source_errors += 1
            return []
        return _parse_reddit_posts(resp.json(), subreddit, stats, source_name)
    except Exception:
        stats.source_errors += 1
        return []


async def fetch_twitter_search(client: httpx.AsyncClient, stats: ScrapeStats) -> list[dict]:
    settings = get_settings()
    if not settings.twitter_bearer_token:
        stats.skipped_auth += 1
        return []

    today_start = _start_of_today_utc(settings.scrape_timezone)
    start_time = today_start.strftime("%Y-%m-%dT%H:%M:%SZ")
    query = settings.twitter_search_query

    resp = await client.get(
        "https://api.twitter.com/2/tweets/search/recent",
        params={
            "query": query,
            "max_results": 25,
            "start_time": start_time,
            "tweet.fields": "created_at,public_metrics,author_id",
            "expansions": "author_id",
            "user.fields": "username,name",
        },
        headers={"Authorization": f"Bearer {settings.twitter_bearer_token}"},
        timeout=20.0,
    )
    if resp.status_code >= 400:
        stats.source_errors += 1
        return []

    payload = resp.json()
    users = {u["id"]: u for u in payload.get("includes", {}).get("users", [])}
    items: list[dict] = []
    for tweet in payload.get("data", []):
        stats.scanned += 1
        text = (tweet.get("text") or "").strip()
        if not text:
            continue
        created = tweet.get("created_at")
        published_at = datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None
        if not is_published_today(published_at):
            stats.skipped_stale += 1
            continue
        author = users.get(tweet.get("author_id", ""), {})
        username = author.get("username", "unknown")
        metrics = tweet.get("public_metrics", {})
        tweet_id = tweet.get("id", "")
        link = f"https://x.com/{username}/status/{tweet_id}"
        title = f"[X] @{username}: {text[:180]}"
        summary = (
            f"{text[:800]}\n"
            f"❤ {metrics.get('like_count', 0)} · "
            f"🔁 {metrics.get('retweet_count', 0)} · "
            f"💬 {metrics.get('reply_count', 0)}"
        )[:1000]
        if not is_tech_topic(text, summary, source_name="X (Twitter)"):
            stats.skipped_non_tech += 1
            continue
        items.append(
            {
                "title": title[:512],
                "source_url": link,
                "summary": summary,
                "published_at": published_at,
                "source_name": "X (Twitter)",
            }
        )
    return items


def _rsshub_base() -> str:
    settings = get_settings()
    base = (settings.rsshub_base_url or "https://rsshub.app").rstrip("/")
    return base


async def fetch_rsshub(
    client: httpx.AsyncClient,
    route: str,
    stats: ScrapeStats,
    source_name: str,
) -> list[dict]:
    url = f"{_rsshub_base()}/{route.lstrip('/')}"
    try:
        resp = await client.get(url, timeout=20.0, follow_redirects=True)
        if resp.status_code >= 400:
            stats.source_errors += 1
            return []
    except Exception:
        stats.source_errors += 1
        return []

    parsed = feedparser.parse(resp.text)
    items: list[dict] = []
    platform = "LinkedIn" if "linkedin" in route else "X"
    for entry in parsed.entries[:30]:
        stats.scanned += 1
        title = getattr(entry, "title", "").strip()
        link = getattr(entry, "link", "").strip()
        if not title or not link:
            continue
        published_at = _parse_entry_published(entry)
        if not is_published_today(published_at):
            stats.skipped_stale += 1
            continue
        summary = _strip_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))[:1000]
        display_title = f"[{platform}] {title}" if not title.startswith("[") else title
        if not is_tech_topic(title, summary, source_name=source_name, source_url=link):
            stats.skipped_non_tech += 1
            continue
        items.append(
            {
                "title": display_title[:512],
                "source_url": link,
                "summary": summary,
                "published_at": published_at,
                "source_name": source_name,
            }
        )
    return items


def _parse_threads_timestamp(raw: str | None) -> datetime | None:
    if not raw:
        return None
    return _parse_iso_datetime(raw.replace("+0000", "+00:00"))


async def _get_scraper_threads_token(session: AsyncSession) -> str | None:
    result = await session.execute(select(Account).order_by(Account.created_at))
    for account in result.scalars():
        if not account.encrypted_token:
            continue
        try:
            return get_cipher().decrypt(account.encrypted_token)
        except Exception:
            continue
    return None


def _parse_threads_source_key(key: str) -> tuple[str, str]:
    """Return (search_mode, query) from threads:keyword:Q or threads:tag:Q."""
    body = key.removeprefix("threads:")
    if body.startswith("tag:"):
        return "TAG", body.removeprefix("tag:")
    if body.startswith("keyword:"):
        return "KEYWORD", body.removeprefix("keyword:")
    return "KEYWORD", body


async def fetch_threads_search(
    session: AsyncSession,
    source_key: str,
    stats: ScrapeStats,
    source_name: str,
) -> list[dict]:
    token = await _get_scraper_threads_token(session)
    if not token:
        stats.skipped_auth += 1
        return []

    search_mode, query = _parse_threads_source_key(source_key)
    if not query.strip():
        stats.source_errors += 1
        return []

    since_ts = int(topic_today_filter().timestamp())
    service = ThreadsService(token)
    try:
        posts = await service.keyword_search(
            query.strip(),
            search_mode=search_mode,
            search_type="RECENT",
            media_type="TEXT",
            since=since_ts,
            limit=20,
        )
    except ThreadsAPIError as exc:
        if exc.status_code in (401, 403):
            stats.skipped_auth += 1
        else:
            stats.source_errors += 1
        return []
    except Exception:
        stats.source_errors += 1
        return []

    items: list[dict] = []
    for post in posts:
        stats.scanned += 1
        if post.get("is_reply"):
            stats.skipped_non_tech += 1
            continue
        text = (post.get("text") or "").strip()
        if not text:
            continue
        published_at = _parse_threads_timestamp(post.get("timestamp"))
        if not is_published_today(published_at):
            stats.skipped_stale += 1
            continue
        username = post.get("username") or "unknown"
        permalink = (post.get("permalink") or "").strip()
        if not permalink:
            continue
        title = f"[Threads] @{username}: {text[:180]}"
        summary = text[:1000]
        if not is_tech_topic(text, summary, source_name=source_name, source_url=permalink):
            stats.skipped_non_tech += 1
            continue
        items.append(
            {
                "title": title[:512],
                "source_url": permalink,
                "summary": summary,
                "published_at": published_at,
                "source_name": THREADS_SOURCE_NAME,
            }
        )
    return items


async def fetch_github_trending(client: httpx.AsyncClient, stats: ScrapeStats) -> list[dict]:
    settings = get_settings()
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ThreadsAutopost/1.0",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    since = _trending_since(14)
    queries = [
        f"stars:>80 pushed:>{since} topic:machine-learning",
        f"stars:>80 pushed:>{since} topic:artificial-intelligence",
        f"stars:>60 pushed:>{since} topic:security",
        f"stars:>100 pushed:>{since} topic:developer-tools OR topic:cli",
        f"stars:>100 pushed:>{since} topic:react OR topic:typescript OR topic:rust",
    ]
    items: list[dict] = []
    seen: set[str] = set()

    for query in queries:
        try:
            resp = await client.get(
                "https://api.github.com/search/repositories",
                params={"q": query, "sort": "stars", "order": "desc", "per_page": 12},
                headers=headers,
                timeout=20.0,
            )
            if resp.status_code >= 400:
                stats.source_errors += 1
                continue
            for repo in resp.json().get("items", []):
                stats.scanned += 1
                full_name = repo.get("full_name") or ""
                if not full_name or full_name in seen:
                    continue
                seen.add(full_name)
                pushed = repo.get("pushed_at")
                published_at = None
                if pushed:
                    published_at = datetime.fromisoformat(pushed.replace("Z", "+00:00"))
                desc = (repo.get("description") or "").strip()
                lang = repo.get("language") or "—"
                stars = repo.get("stargazers_count", 0)
                topics_list = ", ".join(repo.get("topics") or [])[:200]
                summary = (
                    f"{desc}\nBahasa: {lang} | ⭐ {stars:,} stars"
                    + (f"\nTopics: {topics_list}" if topics_list else "")
                )
                title = f"🔥 {full_name}"
                if desc:
                    title = f"🔥 {full_name} — {desc[:100]}"
                if not is_tech_topic(title, summary, source_name=GITHUB_SOURCE_NAME):
                    stats.skipped_non_tech += 1
                    continue
                items.append(
                    {
                        "title": title[:512],
                        "source_url": repo.get("html_url", ""),
                        "summary": summary[:2000],
                        "published_at": published_at,
                        "source_name": GITHUB_SOURCE_NAME,
                    }
                )
        except Exception:
            stats.source_errors += 1
    return items


async def _fetch_source(
    client: httpx.AsyncClient,
    source: ScraperSource,
    stats: ScrapeStats,
    session: AsyncSession,
) -> list[dict]:
    st = source.source_type
    key = source.url
    if st == "github":
        return await fetch_github_trending(client, stats)
    if st == "reddit":
        sub = key.removeprefix("reddit:")
        return await fetch_reddit(client, sub, stats, source.name)
    if st == "twitter":
        return await fetch_twitter_search(client, stats)
    if st == "threads":
        return await fetch_threads_search(session, key, stats, source.name)
    if st == "rsshub":
        route = key.removeprefix("rsshub:")
        return await fetch_rsshub(client, route, stats, source.name)
    return await fetch_rss_source(client, source, stats)


async def scrape_all_sources(session: AsyncSession) -> dict:
    await sync_curated_sources(session)
    await session.flush()

    stats = ScrapeStats()
    stats.purged_stale = await _purge_stale_topics(session)
    await session.flush()

    result = await session.execute(
        select(ScraperSource).where(ScraperSource.enabled.is_(True))
    )
    sources = list(result.scalars())

    existing = await session.execute(select(Topic.source_url))
    known_urls = {row[0] for row in existing.all()}
    async with httpx.AsyncClient(headers={"User-Agent": _REDDIT_UA}) as client:
        for source in sources:
            stats.sources_checked += 1
            try:
                items = await _fetch_source(client, source, stats, session)
            except Exception:
                stats.source_errors += 1
                continue

            added = 0
            for item in items:
                url = item["source_url"]
                if url in known_urls:
                    stats.skipped_duplicate += 1
                    continue
                known_urls.add(url)
                session.add(
                    Topic(
                        title=item["title"][:512],
                        source_url=url,
                        summary=item.get("summary", "")[:2000],
                        published_at=item.get("published_at"),
                        source_name=item.get("source_name", source.name)[:128],
                        status=TopicStatus.NEW.value,
                        fetched_at=datetime.now(timezone.utc),
                    )
                )
                stats.new_topics += 1
                added += 1
            if added:
                stats.by_source[source.name] = stats.by_source.get(source.name, 0) + added

    return stats.to_dict()
