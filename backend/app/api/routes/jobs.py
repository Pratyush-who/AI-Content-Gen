"""Background job REST API endpoints (no AI logic inside route handlers)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_job_service
from app.schemas.jobs import JobCreateRequest, JobListResponse, JobResponse
from app.services.job_service import JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    body: JobCreateRequest,
    service: JobService = Depends(get_job_service),
) -> JobResponse:
    job = service.create_and_enqueue_job(
        job_type=body.job_type,
        label=body.label,
        user_id=body.user_id,
        payload=body.payload,
        max_attempts=body.max_attempts,
    )
    return JobResponse.model_validate(job)


@router.get("", response_model=JobListResponse)
def list_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    job_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: JobService = Depends(get_job_service),
) -> JobListResponse:
    items = service.list_jobs(
        status=status_filter,
        job_type=job_type,
        limit=limit,
        offset=offset,
    )
    return JobListResponse(
        items=[JobResponse.model_validate(item) for item in items],
        count=len(items),
    )


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: uuid.UUID,
    service: JobService = Depends(get_job_service),
) -> JobResponse:
    job = service.get_job(job_id)
    return JobResponse.model_validate(job)


@router.post("/{job_id}/retry", response_model=JobResponse)
def retry_job(
    job_id: uuid.UUID,
    service: JobService = Depends(get_job_service),
) -> JobResponse:
    job = service.retry_job(job_id)
    return JobResponse.model_validate(job)


@router.post("/{job_id}/cancel", response_model=JobResponse)
def cancel_job(
    job_id: uuid.UUID,
    service: JobService = Depends(get_job_service),
) -> JobResponse:
    job = service.cancel_job(job_id)
    return JobResponse.model_validate(job)
