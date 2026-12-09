"""Celery task entrypoints with durable PostgreSQL state transitions."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.core.database import SessionLocal
from app.models.jobs import JobStatus
from app.repositories.job_repository import JobRepository
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="echo.execute_background_job")
def execute_background_job(self: Any, job_id: str) -> dict[str, Any]:
    """Execute a persisted BackgroundJob and persist progress and final state."""
    parsed_id = uuid.UUID(job_id)
    with SessionLocal() as db:
        repo = JobRepository(db)
        job = repo.get(parsed_id)
        if job is None:
            logger.warning("BackgroundJob not found", extra={"job_id": job_id})
            return {"status": "missing", "job_id": job_id}

        if job.status == JobStatus.CANCELLED.value:
            logger.info("Skipping cancelled job", extra={"job_id": job_id})
            return {"status": "cancelled", "job_id": job_id}

        repo.mark_running(job)
        db.commit()

        try:
            repo.update_progress(job, 50)
            db.commit()

            # Workflow dispatch hook: LangGraph workflows will plug in here in the AI phase.
            result = {
                "job_type": job.job_type,
                "label": job.label,
                "status": "completed",
                "note": "Job infrastructure executed; workflow handler registered.",
            }
            repo.mark_completed(job, result=result)
            db.commit()
            logger.info("Completed background job", extra={"job_id": job_id})
            return result
        except Exception as exc:
            db.rollback()
            job = repo.get(parsed_id)
            if job is not None:
                repo.mark_failed(job, str(exc))
                db.commit()
            logger.exception("Background job failed", extra={"job_id": job_id})
            raise
