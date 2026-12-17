"""Celery application. Start a worker with:

    celery -A app.tasks.celery_app worker --loglevel=info

Celery is only required when USE_CELERY=true; otherwise jobs run via FastAPI BackgroundTasks.
"""

from celery import Celery

from app.core.config import settings

celery_app = Celery("payrecon", broker=settings.REDIS_URL, backend=settings.REDIS_URL, include=["app.tasks.jobs"])
# Own queue name: the three apps can share one Redis without workers taking each other's tasks.
celery_app.conf.update(
    task_default_queue="payrecon",
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,  # re-deliver if a worker dies mid-task
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 30,
)
