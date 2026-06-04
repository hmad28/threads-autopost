from celery import Celery
from celery.schedules import crontab

from threads_core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "threads_worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "scrape-topics-daily": {
            "task": "tasks.scrape_topics",
            "schedule": crontab(hour=6, minute=0),
        },
        "rank-topics-daily": {
            "task": "tasks.rank_topics",
            "schedule": crontab(hour=6, minute=30),
        },
        "publish-due-posts": {
            "task": "tasks.publish_due_posts",
            "schedule": crontab(minute="*/1"),
        },
        "refresh-expiring-tokens": {
            "task": "tasks.refresh_expiring_tokens",
            "schedule": crontab(hour=3, minute=0),
        },
    },
)
