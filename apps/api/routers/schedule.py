from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from threads_core.database import get_db
from threads_core.models import DraftStatus, PostDraft, ScheduleStatus, ScheduledPost
from threads_core.schemas import ScheduledPostCreate, ScheduledPostOut

router = APIRouter()


@router.get("", response_model=list[ScheduledPostOut])
async def list_scheduled(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(ScheduledPost)
        .options(selectinload(ScheduledPost.draft))
        .order_by(ScheduledPost.scheduled_at.asc())
    )
    posts = list(result.scalars())
    out = []
    for post in posts:
        item = ScheduledPostOut.model_validate(post)
        if post.draft:
            from threads_core.schemas import PostDraftOut

            item.draft = PostDraftOut.model_validate(post.draft)
        out.append(item)
    return out


@router.post("", response_model=ScheduledPostOut)
async def schedule_post(body: ScheduledPostCreate, db: AsyncSession = Depends(get_db)):
    draft = await db.get(PostDraft, body.draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")

    existing = await db.execute(
        select(ScheduledPost).where(ScheduledPost.draft_id == body.draft_id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Draft already scheduled")

    scheduled_at = body.scheduled_at or datetime.now(timezone.utc)
    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

    post = ScheduledPost(
        draft_id=body.draft_id,
        account_id=body.account_id,
        scheduled_at=scheduled_at,
        status=ScheduleStatus.PENDING.value,
    )
    draft.status = DraftStatus.SCHEDULED.value
    draft.account_id = body.account_id
    db.add(post)
    await db.flush()
    return ScheduledPostOut.model_validate(post)


@router.delete("/{schedule_id}")
async def cancel_schedule(schedule_id: str, db: AsyncSession = Depends(get_db)):
    post = await db.get(ScheduledPost, schedule_id)
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")
    post.status = ScheduleStatus.CANCELLED.value
    draft = await db.get(PostDraft, post.draft_id)
    if draft:
        draft.status = DraftStatus.APPROVED.value
    return {"ok": True}


@router.post("/{schedule_id}/retry")
async def retry_schedule(schedule_id: str):
    from worker_client import enqueue_publish_by_schedule

    task_id = enqueue_publish_by_schedule(schedule_id)
    return {"task_id": task_id}
