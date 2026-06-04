"""Enqueue Celery tasks from the API (graceful fallback if worker offline)."""

from threads_core.config import get_settings


def _get_celery():
    try:
        from celery import Celery

        settings = get_settings()
        app = Celery(
            "threads_worker",
            broker=settings.celery_broker_url,
            backend=settings.celery_result_backend,
        )
        app.conf.broker_connection_timeout = 2
        return app
    except Exception:
        return None


def _send(task_name: str, *args) -> str:
    celery = _get_celery()
    if not celery:
        return "sync-pending"
    try:
        result = celery.send_task(task_name, args=list(args) if args else None, ignore_result=True)
        return result.id
    except Exception:
        return "sync-pending"


def enqueue_scrape() -> str:
    return _send("tasks.scrape_topics")


def enqueue_rank() -> str:
    return _send("tasks.rank_topics")


def enqueue_generate(topic_id: str, account_id: str | None, count: int) -> str:
    return _send("tasks.generate_variants", topic_id, account_id, count)


def enqueue_publish(draft_id: str, account_id: str, immediate: bool = True) -> str:
    return _send("tasks.publish_draft", draft_id, account_id)


def enqueue_publish_by_schedule(schedule_id: str) -> str:
    return _send("tasks.publish_scheduled", schedule_id)
