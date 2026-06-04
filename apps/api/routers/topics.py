from fastapi import APIRouter, Depends, HTTPException, Query

from sqlalchemy import func, select

from sqlalchemy.ext.asyncio import AsyncSession



from threads_core.database import get_db

from threads_core.models import ScraperSource, Topic, TopicStatus

from threads_core.schemas import ScraperSourceCreate, ScraperSourceOut, TopicOut, TopicStatusUpdate

from threads_core.services.scraper import (
    inbox_date_criterion,
    scrape_all_sources,
    sync_curated_sources,
    topic_today_end_filter,
    topic_today_filter,
)



router = APIRouter()





@router.get("/stats")

async def topic_stats(

    today_only: bool = Query(True),

    db: AsyncSession = Depends(get_db),

):

    by_status: dict[str, int] = {}

    for st in TopicStatus:

        q = select(func.count()).select_from(Topic).where(Topic.status == st.value)

        if today_only:

            q = q.where(inbox_date_criterion(True))

        by_status[st.value] = await db.scalar(q) or 0



    total = sum(v for k, v in by_status.items() if k != TopicStatus.REJECTED.value)



    sources = await db.execute(

        select(ScraperSource).where(ScraperSource.enabled.is_(True)).order_by(ScraperSource.name)

    )

    return {

        "total": total,

        "by_status": by_status,

        "today_only": today_only,

        "sources": [{"name": s.name, "type": s.source_type} for s in sources.scalars()],

    }





@router.get("/sources/list", response_model=list[ScraperSourceOut])

async def list_sources(db: AsyncSession = Depends(get_db)):

    result = await db.execute(select(ScraperSource).order_by(ScraperSource.name))

    return list(result.scalars())





@router.post("/scrape")

async def trigger_scrape(db: AsyncSession = Depends(get_db)):

    from worker_client import enqueue_scrape



    task_id = enqueue_scrape()

    if task_id == "sync-pending":

        result = await scrape_all_sources(db)

        return {

            "task_id": "sync",

            "message": "Scrape selesai",

            **result,

        }

    return {"task_id": task_id, "message": "Scrape job queued"}





@router.post("/sources/sync")

async def sync_sources(db: AsyncSession = Depends(get_db)):

    await sync_curated_sources(db)

    result = await db.execute(

        select(ScraperSource).where(ScraperSource.enabled.is_(True)).order_by(ScraperSource.name)

    )

    sources = list(result.scalars())

    return {"synced": len(sources), "sources": [{"name": s.name, "type": s.source_type} for s in sources]}





@router.post("/rank")

async def trigger_rank(db: AsyncSession = Depends(get_db)):

    from worker_client import enqueue_rank



    task_id = enqueue_rank()

    if task_id == "sync-pending":

        from threads_core.services.ai import get_ai_service



        result = await db.execute(

            select(Topic)

            .where(Topic.status == TopicStatus.NEW.value)

            .where(inbox_date_criterion(True))

            .limit(50)

        )

        topics = list(result.scalars())

        if not topics:

            return {"task_id": "sync", "ranked": 0}

        ai = await get_ai_service(db)

        payload = [

            {

                "title": t.title,

                "summary": t.summary[:300],

                "source_url": t.source_url,

                "published_at": t.published_at.isoformat() if t.published_at else None,

            }

            for t in topics

        ]

        ranked = await ai.rank_topics(payload)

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

        return {"task_id": "sync", "ranked": ranked_count, "message": "Ranking completed inline"}

    return {"task_id": task_id, "message": "AI ranking job queued"}





@router.post("/sources", response_model=ScraperSourceOut)

async def create_source(body: ScraperSourceCreate, db: AsyncSession = Depends(get_db)):

    source = ScraperSource(

        name=body.name,

        url=body.url,

        source_type=body.source_type,

        enabled=body.enabled,

    )

    db.add(source)

    await db.flush()

    return source





@router.delete("/sources/{source_id}")

async def delete_source(source_id: str, db: AsyncSession = Depends(get_db)):

    source = await db.get(ScraperSource, source_id)

    if not source:

        raise HTTPException(status_code=404, detail="Source not found")

    await db.delete(source)

    return {"ok": True}





@router.get("", response_model=list[TopicOut])

async def list_topics(

    status: str | None = Query(None),

    today_only: bool = Query(True),

    db: AsyncSession = Depends(get_db),

):

    query = select(Topic).order_by(

        Topic.published_at.desc().nullslast(),

        Topic.ai_score.desc().nullslast(),

        Topic.created_at.desc(),

    )

    if status:

        query = query.where(Topic.status == status)

    else:

        query = query.where(Topic.status != TopicStatus.REJECTED.value)

    if today_only:

        query = query.where(inbox_date_criterion(True))

    result = await db.execute(query)

    return list(result.scalars())





@router.get("/{topic_id}", response_model=TopicOut)

async def get_topic(topic_id: str, db: AsyncSession = Depends(get_db)):

    topic = await db.get(Topic, topic_id)

    if not topic:

        raise HTTPException(status_code=404, detail="Topic not found")

    return topic





@router.patch("/{topic_id}/status", response_model=TopicOut)

async def update_topic_status(

    topic_id: str,

    body: TopicStatusUpdate,

    db: AsyncSession = Depends(get_db),

):

    valid = {s.value for s in TopicStatus}

    if body.status not in valid:

        raise HTTPException(status_code=400, detail=f"Invalid status. Use: {valid}")

    topic = await db.get(Topic, topic_id)

    if not topic:

        raise HTTPException(status_code=404, detail="Topic not found")

    topic.status = body.status

    return topic


