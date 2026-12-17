"""Job functions. Each opens its own DB session so it can run in a Celery worker or a background thread."""

from fastapi import BackgroundTasks

from app.core.config import settings
from app.core.database import SessionLocal
from app.services import import_service, reconciliation_service


def run_reconciliation_job(run_id: int) -> None:
    with SessionLocal() as db:
        reconciliation_service.execute_run(db, run_id)


def process_upload_job(upload_id: int) -> None:
    with SessionLocal() as db:
        import_service.process_upload(db, upload_id)


if settings.USE_CELERY:
    from app.tasks.celery_app import celery_app

    run_reconciliation_task = celery_app.task(name="payrecon.run_reconciliation")(run_reconciliation_job)
    process_upload_task = celery_app.task(name="payrecon.process_upload")(process_upload_job)


def enqueue_reconciliation(run_id: int, background: BackgroundTasks) -> None:
    if settings.USE_CELERY:
        run_reconciliation_task.delay(run_id)
    else:
        background.add_task(run_reconciliation_job, run_id)
