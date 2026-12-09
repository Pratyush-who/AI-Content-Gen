"""Repository for BackgroundJob and AgentExecution persistence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.jobs import AgentExecution, BackgroundJob, JobStatus
from app.repositories.base import BaseRepository


class JobRepository(BaseRepository[BackgroundJob]):
    def __init__(self, db: Session) -> None:
        super().__init__(db, BackgroundJob)

    def list_jobs(
        self,
        *,
        status: str | None = None,
        job_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[BackgroundJob]:
        stmt = select(BackgroundJob).order_by(BackgroundJob.created_at.desc())
        if status is not None:
            stmt = stmt.where(BackgroundJob.status == status)
        if job_type is not None:
            stmt = stmt.where(BackgroundJob.job_type == job_type)
        stmt = stmt.offset(offset).limit(limit)
        return list(self.db.scalars(stmt).all())

    def create_job(
        self,
        *,
        job_type: str,
        label: str,
        user_id: uuid.UUID | None = None,
        payload: dict[str, Any] | None = None,
        max_attempts: int = 3,
    ) -> BackgroundJob:
        job = BackgroundJob(
            user_id=user_id,
            job_type=job_type,
            label=label,
            status=JobStatus.PENDING.value,
            progress=0,
            payload_json=payload or {},
            max_attempts=max_attempts,
        )
        return self.add(job)

    def mark_queued(self, job: BackgroundJob, celery_task_id: str | None = None) -> BackgroundJob:
        job.status = JobStatus.QUEUED.value
        if celery_task_id is not None:
            job.celery_task_id = celery_task_id
        self.db.flush()
        return job

    def mark_running(self, job: BackgroundJob) -> BackgroundJob:
        job.status = JobStatus.RUNNING.value
        job.attempt_count += 1
        if job.started_at is None:
            job.started_at = datetime.now(UTC)
        job.error_message = None
        self.db.flush()
        return job

    def update_progress(
        self, job: BackgroundJob, progress: int, result_partial: dict[str, Any] | None = None
    ) -> BackgroundJob:
        job.progress = max(0, min(100, progress))
        if result_partial is not None:
            job.result_json = result_partial
        self.db.flush()
        return job

    def mark_completed(
        self, job: BackgroundJob, result: dict[str, Any] | None = None
    ) -> BackgroundJob:
        job.status = JobStatus.COMPLETED.value
        job.progress = 100
        job.result_json = result or {}
        job.completed_at = datetime.now(UTC)
        self.db.flush()
        return job

    def mark_failed(self, job: BackgroundJob, error_message: str) -> BackgroundJob:
        job.status = JobStatus.FAILED.value
        job.error_message = error_message
        job.completed_at = datetime.now(UTC)
        self.db.flush()
        return job

    def mark_cancelled(self, job: BackgroundJob) -> BackgroundJob:
        job.status = JobStatus.CANCELLED.value
        job.completed_at = datetime.now(UTC)
        self.db.flush()
        return job

    def mark_interrupted_jobs(self) -> list[BackgroundJob]:
        """Recover stale running/queued jobs after an unexpected worker/host shutdown."""
        stmt = select(BackgroundJob).where(
            BackgroundJob.status.in_([JobStatus.RUNNING.value, JobStatus.QUEUED.value])
        )
        stale = list(self.db.scalars(stmt).all())
        for job in stale:
            job.status = JobStatus.INTERRUPTED.value
            job.error_message = "Job interrupted by worker or host shutdown; safe to retry."
        self.db.flush()
        return stale

    def record_execution(
        self,
        *,
        job_id: uuid.UUID,
        agent_name: str,
        workflow_node: str,
        status: str,
        input_json: dict[str, Any] | None = None,
        output_json: dict[str, Any] | None = None,
        error_message: str | None = None,
        duration_ms: int | None = None,
    ) -> AgentExecution:
        execution = AgentExecution(
            job_id=job_id,
            agent_name=agent_name,
            workflow_node=workflow_node,
            status=status,
            input_json=input_json or {},
            output_json=output_json,
            error_message=error_message,
            duration_ms=duration_ms,
        )
        self.db.add(execution)
        self.db.flush()
        return execution
