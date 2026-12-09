"""Service layer for durable background job lifecycle, retry, and recovery."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.models.jobs import BackgroundJob, JobStatus
from app.repositories.job_repository import JobRepository
from app.workers.celery_app import celery_app
from app.workers.tasks import execute_background_job

logger = logging.getLogger(__name__)

EnqueueFn = Callable[[uuid.UUID], str]
RevokeFn = Callable[[str], None]


def _default_enqueue(job_id: uuid.UUID) -> str:
    async_result = execute_background_job.delay(str(job_id))
    return str(async_result.id)


def _default_revoke(task_id: str) -> None:
    celery_app.control.revoke(task_id, terminate=False)


class JobService:
    """Coordinates durable DB job records with Celery/Redis queue execution."""

    def __init__(
        self,
        db: Session,
        enqueue_fn: EnqueueFn | None = None,
        revoke_fn: RevokeFn | None = None,
    ) -> None:
        self.db = db
        self.repo = JobRepository(db)
        self.enqueue_fn = enqueue_fn or _default_enqueue
        self.revoke_fn = revoke_fn or _default_revoke

    def create_and_enqueue_job(
        self,
        *,
        job_type: str,
        label: str,
        user_id: uuid.UUID | None = None,
        payload: dict[str, Any] | None = None,
        max_attempts: int = 3,
    ) -> BackgroundJob:
        # 1. Persist job record before enqueueing so no work is lost on broker failure.
        job = self.repo.create_job(
            job_type=job_type,
            label=label,
            user_id=user_id,
            payload=payload,
            max_attempts=max_attempts,
        )
        self.db.commit()

        # 2. Enqueue to Celery/Redis and record celery_task_id.
        try:
            task_id = self.enqueue_fn(job.id)
            self.repo.mark_queued(job, celery_task_id=task_id)
            self.db.commit()
            self.db.refresh(job)
            logger.info(
                "Created and queued job",
                extra={"job_id": str(job.id), "task_id": task_id},
            )
            return job
        except Exception as exc:
            self.repo.mark_failed(job, f"Failed to enqueue job: {exc}")
            self.db.commit()
            logger.exception("Failed to enqueue job", extra={"job_id": str(job.id)})
            raise EchoError(
                code="JOB_ENQUEUE_FAILED",
                message="Job was persisted but could not be enqueued to the worker broker.",
                status_code=503,
                details={"job_id": str(job.id)},
            ) from exc

    def list_jobs(
        self,
        *,
        status: str | None = None,
        job_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[BackgroundJob]:
        return self.repo.list_jobs(
            status=status,
            job_type=job_type,
            limit=limit,
            offset=offset,
        )

    def get_job(self, job_id: uuid.UUID) -> BackgroundJob:
        job = self.repo.get(job_id)
        if job is None:
            raise EchoError(
                code="JOB_NOT_FOUND",
                message=f"Job {job_id} not found.",
                status_code=404,
            )
        return job

    def retry_job(self, job_id: uuid.UUID) -> BackgroundJob:
        job = self.get_job(job_id)
        retryable = {
            JobStatus.FAILED.value,
            JobStatus.INTERRUPTED.value,
            JobStatus.CANCELLED.value,
        }
        if job.status not in retryable:
            raise EchoError(
                code="JOB_NOT_RETRYABLE",
                message=f"Job in state '{job.status}' cannot be retried.",
                status_code=409,
            )
        if job.attempt_count >= job.max_attempts:
            raise EchoError(
                code="MAX_ATTEMPTS_EXCEEDED",
                message=f"Job has reached max attempts ({job.max_attempts}).",
                status_code=409,
            )

        job.status = JobStatus.PENDING.value
        job.progress = 0
        job.error_message = None
        job.completed_at = None
        self.db.commit()

        try:
            task_id = self.enqueue_fn(job.id)
            self.repo.mark_queued(job, celery_task_id=task_id)
            self.db.commit()
            self.db.refresh(job)
            logger.info(
                "Retried job",
                extra={"job_id": str(job.id), "task_id": task_id},
            )
            return job
        except Exception as exc:
            self.repo.mark_failed(job, f"Retry enqueue failed: {exc}")
            self.db.commit()
            raise EchoError(
                code="JOB_ENQUEUE_FAILED",
                message="Retry failed while enqueueing to worker broker.",
                status_code=503,
            ) from exc

    def cancel_job(self, job_id: uuid.UUID) -> BackgroundJob:
        job = self.get_job(job_id)
        non_cancellable = {
            JobStatus.COMPLETED.value,
            JobStatus.FAILED.value,
            JobStatus.CANCELLED.value,
        }
        if job.status in non_cancellable:
            raise EchoError(
                code="JOB_NOT_CANCELLABLE",
                message=f"Job in terminal state '{job.status}' cannot be cancelled.",
                status_code=409,
            )
        if job.celery_task_id:
            try:
                self.revoke_fn(job.celery_task_id)
            except Exception:
                logger.warning(
                    "Best-effort Celery revoke failed",
                    extra={"job_id": str(job.id), "task_id": job.celery_task_id},
                )
        self.repo.mark_cancelled(job)
        self.db.commit()
        self.db.refresh(job)
        logger.info("Cancelled job", extra={"job_id": str(job.id)})
        return job

    def recover_interrupted_jobs(self) -> list[BackgroundJob]:
        recovered = self.repo.mark_interrupted_jobs()
        self.db.commit()
        if recovered:
            logger.warning(
                "Marked interrupted jobs on startup recovery",
                extra={"count": len(recovered)},
            )
        return recovered
