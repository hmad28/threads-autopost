import asyncio
from datetime import datetime, timedelta, timezone

from celery_app import celery_app
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from threads_core.crypto import get_cipher
from threads_core.database import get_session_factory, init_db
from threads_core.models import (
    Account,
    DraftStatus,
    PostDraft,
    ScheduleStatus,
    ScheduledPost,
    Topic,
    TopicStatus,
)
from threads_core.services.ai import get_ai_service
from threads_core.services.media import build_public_media_url
from threads_core.services.scraper import inbox_date_criterion, scrape_all_sources
from threads_core.services.settings_store import get_media_public_base_url
from threads_core.services.threads import ThreadsAPIError, ThreadsOAuthService, get_threads_service


def run_async(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@celery_app.task(name="tasks.scrape_topics")
def scrape_topics():
    async def _run():
        await init_db()
        factory = get_session_factory()
        async with factory() as session:
            count = await scrape_all_sources(session)
            await session.commit()
            return count

    return run_async(_run())


@celery_app.task(name="tasks.rank_topics")
def rank_topics():
    async def _run():
        await init_db()
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(
                select(Topic)
                .where(Topic.status == TopicStatus.NEW.value)
                .where(inbox_date_criterion(True))
                .limit(50)
            )
            topics = list(result.scalars())
            if not topics:
                return {"ranked": 0}

            ai = await get_ai_service(session)
            payload = [
                {
                    "title": t.title,
                    "summary": t.summary[:300],
                    "source_url": t.source_url,
                    "published_at": t.published_at.isoformat() if t.published_at else None,
                }
                for t in topics
            ]
            try:
                ranked = await ai.rank_topics(payload)
            except Exception as exc:
                return {"error": str(exc), "ranked": 0}

            title_map = {t.title.lower().strip(): t for t in topics}
            ranked_count = 0
            for item in ranked:
                title_key = str(item.get("title", "")).lower().strip()
                topic = title_map.get(title_key)
                if not topic:
                    for t in topics:
                        if t.title.lower() in title_key or title_key in t.title.lower():
                            topic = t
                            break
                if topic:
                    score = float(item.get("score", 0))
                    topic.ai_score = score
                    topic.ai_reason = str(item.get("reason", ""))
                    if score < 5:
                        topic.status = TopicStatus.REJECTED.value
                    ranked_count += 1
            await session.commit()
            return {"ranked": ranked_count}

    return run_async(_run())


@celery_app.task(name="tasks.generate_variants")
def generate_variants(topic_id: str, account_id: str | None = None, count: int = 4):
    async def _run():
        await init_db()
        factory = get_session_factory()
        async with factory() as session:
            topic = await session.get(Topic, topic_id)
            if not topic:
                return {"error": "Topic not found"}

            persona = {
                "tone": "casual, insightful",
                "language": "id",
                "max_length": 500,
                "niche": "AI, tech, productivity",
            }
            if account_id:
                account = await session.get(Account, account_id)
                if account and account.persona_config:
                    persona = account.persona_config

            ai = await get_ai_service(session)
            variants = await ai.generate_post_variants(
                {"title": topic.title, "summary": topic.summary, "source_url": topic.source_url},
                persona,
                count,
            )
            draft_ids = []
            for variant in variants:
                draft = PostDraft(
                    topic_id=topic.id,
                    account_id=account_id,
                    content=str(variant.get("content", ""))[:500],
                    media_type=str(variant.get("media_type", "TEXT")).upper(),
                    image_prompt=str(variant.get("image_prompt", "")),
                    status=DraftStatus.DRAFT.value,
                )
                session.add(draft)
                await session.flush()
                draft_ids.append(draft.id)

            topic.status = TopicStatus.USED.value
            await session.commit()
            return {"draft_ids": draft_ids}

    return run_async(_run())


async def _publish_draft_inner(session, draft_id: str, account_id: str) -> dict:
    draft = await session.get(PostDraft, draft_id)
    account = await session.get(Account, account_id)
    if not draft or not account:
        return {"error": "Draft or account not found"}

    service = get_threads_service(account.encrypted_token)

    try:
        limit = await service.get_publishing_limit(account.threads_user_id)
        data = limit.get("data", [{}])[0] if limit.get("data") else limit
        usage = int(data.get("quota_usage", 0))
        config = data.get("config", {})
        total = int(config.get("quota_total", 250))
        if usage >= total:
            return {"error": f"Rate limit reached ({usage}/{total})"}
    except ThreadsAPIError:
        pass

    media_urls = []
    media_type = draft.media_type or "TEXT"
    if draft.media_refs:
        base = await get_media_public_base_url(session)
        if not base:
            return {"error": "MEDIA_PUBLIC_BASE_URL not configured"}
        for ref in draft.media_refs:
            media_urls.append(build_public_media_url(ref, account_id))
        if len(draft.media_refs) >= 2:
            media_type = "CAROUSEL"
        elif len(draft.media_refs) == 1:
            media_type = "IMAGE"

    try:
        container_id, media_id = await service.publish_draft(
            account.threads_user_id,
            draft.content,
            media_type,
            media_urls,
        )
        draft.status = DraftStatus.PUBLISHED.value
        return {
            "container_id": container_id,
            "threads_media_id": media_id,
            "status": "published",
        }
    except ThreadsAPIError as exc:
        draft.status = DraftStatus.FAILED.value
        return {"error": str(exc), "status": "failed"}


@celery_app.task(name="tasks.publish_draft", bind=True, max_retries=3)
def publish_draft(self, draft_id: str, account_id: str):
    async def _run():
        await init_db()
        factory = get_session_factory()
        async with factory() as session:
            result = await _publish_draft_inner(session, draft_id, account_id)
            await session.commit()
            return result

    outcome = run_async(_run())
    if outcome.get("error") and outcome.get("status") != "failed":
        raise self.retry(countdown=60 * (2 ** self.request.retries))
    return outcome


@celery_app.task(name="tasks.publish_scheduled", bind=True, max_retries=3)
def publish_scheduled(self, schedule_id: str):
    async def _run():
        await init_db()
        factory = get_session_factory()
        async with factory() as session:
            post = await session.get(
                ScheduledPost,
                schedule_id,
                options=[selectinload(ScheduledPost.draft)],
            )
            if not post:
                return {"error": "Schedule not found"}
            if post.status == ScheduleStatus.CANCELLED.value:
                return {"skipped": True}

            post.status = ScheduleStatus.PROCESSING.value
            await session.flush()

            result = await _publish_draft_inner(session, post.draft_id, post.account_id)
            if result.get("status") == "published":
                post.status = ScheduleStatus.PUBLISHED.value
                post.published_at = datetime.now(timezone.utc)
                post.container_id = result.get("container_id")
                post.threads_media_id = result.get("threads_media_id")
                post.publish_result = "ok"
            else:
                post.status = ScheduleStatus.FAILED.value
                post.publish_result = result.get("error", "unknown error")
                post.retry_count += 1

            await session.commit()
            return result

    outcome = run_async(_run())
    if outcome.get("error") and not outcome.get("skipped"):
        raise self.retry(countdown=60 * (2 ** self.request.retries))
    return outcome


@celery_app.task(name="tasks.publish_due_posts")
def publish_due_posts():
    async def _run():
        await init_db()
        factory = get_session_factory()
        now = datetime.now(timezone.utc)
        async with factory() as session:
            result = await session.execute(
                select(ScheduledPost).where(
                    ScheduledPost.status == ScheduleStatus.PENDING.value,
                    ScheduledPost.scheduled_at <= now,
                )
            )
            due = list(result.scalars())
            queued = []
            for post in due:
                publish_scheduled.delay(post.id)
                queued.append(post.id)
            return {"queued": queued}

    return run_async(_run())


@celery_app.task(name="tasks.refresh_expiring_tokens")
def refresh_expiring_tokens():
    async def _run():
        await init_db()
        factory = get_session_factory()
        threshold = datetime.now(timezone.utc) + timedelta(days=7)
        async with factory() as session:
            result = await session.execute(select(Account))
            accounts = list(result.scalars())
            refreshed = []
            oauth = ThreadsOAuthService()
            cipher = get_cipher()
            for account in accounts:
                expires = account.token_expires_at
                if expires and expires.tzinfo is None:
                    expires = expires.replace(tzinfo=timezone.utc)
                if expires and expires <= threshold:
                    try:
                        token = cipher.decrypt(account.encrypted_token)
                        data = await oauth.refresh_token(token)
                        account.encrypted_token = cipher.encrypt(data["access_token"])
                        account.token_expires_at = data["expires_at"]
                        refreshed.append(account.id)
                    except Exception:
                        continue
            await session.commit()
            return {"refreshed": refreshed}

    return run_async(_run())
