from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.database import get_db
from threads_core.models import Account, DraftStatus, PostDraft, Topic, TopicStatus
from threads_core.schemas import (
    GenerateVariantsRequest,
    PostDraftCreate,
    PostDraftOut,
    PostDraftUpdate,
    PublishNowRequest,
)

router = APIRouter()


@router.get("", response_model=list[PostDraftOut])
async def list_drafts(
    topic_id: str | None = None,
    account_id: str | None = None,
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(PostDraft).order_by(PostDraft.created_at.desc())
    if topic_id:
        query = query.where(PostDraft.topic_id == topic_id)
    if account_id:
        query = query.where(PostDraft.account_id == account_id)
    if status:
        query = query.where(PostDraft.status == status)
    result = await db.execute(query)
    return list(result.scalars())


@router.get("/{draft_id}", response_model=PostDraftOut)
async def get_draft(draft_id: str, db: AsyncSession = Depends(get_db)):
    draft = await db.get(PostDraft, draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return draft


@router.post("", response_model=PostDraftOut)
async def create_draft(body: PostDraftCreate, db: AsyncSession = Depends(get_db)):
    draft = PostDraft(
        topic_id=body.topic_id,
        account_id=body.account_id,
        content=body.content,
        media_refs=body.media_refs,
        media_type=body.media_type,
        image_prompt=body.image_prompt,
        status=DraftStatus.DRAFT.value,
    )
    db.add(draft)
    await db.flush()
    return draft


@router.patch("/{draft_id}", response_model=PostDraftOut)
async def update_draft(
    draft_id: str,
    body: PostDraftUpdate,
    db: AsyncSession = Depends(get_db),
):
    draft = await db.get(PostDraft, draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    if body.content is not None:
        draft.content = body.content
    if body.account_id is not None:
        draft.account_id = body.account_id
    if body.media_refs is not None:
        draft.media_refs = body.media_refs
    if body.media_type is not None:
        draft.media_type = body.media_type
    if body.status is not None:
        draft.status = body.status
    if body.image_prompt is not None:
        draft.image_prompt = body.image_prompt
    return draft


@router.post("/generate", response_model=list[PostDraftOut])
async def generate_variants(body: GenerateVariantsRequest, db: AsyncSession = Depends(get_db)):
    topic = await db.get(Topic, body.topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")

    persona = {
        "tone": "casual, insightful",
        "language": "id",
        "max_length": 500,
        "niche": "technology, software, AI, gadgets, startups, developer tools",
    }
    if body.account_id:
        account = await db.get(Account, body.account_id)
        if account and account.persona_config:
            persona = account.persona_config

    from threads_core.services.ai import get_ai_service

    ai = await get_ai_service(db)
    try:
        variants = await ai.generate_post_variants(
            {"title": topic.title, "summary": topic.summary, "source_url": topic.source_url},
            persona,
            body.count,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"AI generation failed: {exc}") from exc

    created = []
    for variant in variants:
        draft = PostDraft(
            topic_id=topic.id,
            account_id=body.account_id,
            content=str(variant.get("content", ""))[:500],
            media_type=str(variant.get("media_type", "TEXT")).upper(),
            image_prompt=str(variant.get("image_prompt", "")),
            status=DraftStatus.DRAFT.value,
        )
        db.add(draft)
        created.append(draft)

    topic.status = TopicStatus.USED.value
    await db.flush()
    return created


@router.post("/generate-async")
async def generate_variants_async(body: GenerateVariantsRequest):
    from worker_client import enqueue_generate

    task_id = enqueue_generate(body.topic_id, body.account_id, body.count)
    return {"task_id": task_id}


@router.post("/publish-now")
async def publish_now(body: PublishNowRequest, db: AsyncSession = Depends(get_db)):
    from worker_client import enqueue_publish

    task_id = enqueue_publish(body.draft_id, body.account_id)
    if task_id == "sync-pending":
        from threads_core.models import Account, DraftStatus, PostDraft
        from threads_core.services.media import build_public_media_url
        from threads_core.services.settings_store import get_media_public_base_url
        from threads_core.services.threads import ThreadsAPIError, get_threads_service

        draft = await db.get(PostDraft, body.draft_id)
        account = await db.get(Account, body.account_id)
        if not draft or not account:
            raise HTTPException(status_code=404, detail="Draft or account not found")

        service = get_threads_service(account.encrypted_token)
        media_urls = []
        media_type = draft.media_type or "TEXT"
        if draft.media_refs:
            base = await get_media_public_base_url(db)
            if not base:
                raise HTTPException(status_code=400, detail="MEDIA_PUBLIC_BASE_URL not configured")
            for ref in draft.media_refs:
                media_urls.append(build_public_media_url(ref, body.account_id))
            if len(draft.media_refs) >= 2:
                media_type = "CAROUSEL"
            elif len(draft.media_refs) == 1:
                media_type = "IMAGE"

        try:
            container_id, media_id = await service.publish_draft(
                account.threads_user_id, draft.content, media_type, media_urls
            )
            draft.status = DraftStatus.PUBLISHED.value
            return {
                "task_id": "sync",
                "container_id": container_id,
                "threads_media_id": media_id,
            }
        except ThreadsAPIError as exc:
            draft.status = DraftStatus.FAILED.value
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"task_id": task_id}
