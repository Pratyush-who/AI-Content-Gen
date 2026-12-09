"""Tests for durable job lifecycle, API routes, retry, cancel, and recovery."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.models.jobs import JobStatus
from app.repositories.job_repository import JobRepository
from app.services.job_service import JobService


def test_create_list_get_job_and_health(
    client: TestClient, queue_recorder: dict[str, list[str]]
) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["database"]["connected"] is True

    create_resp = client.post(
        "/api/jobs",
        json={
            "job_type": "generate_drafts",
            "label": "Generate initial draft",
            "payload": {"topic": "pgvector"},
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["status"] == JobStatus.QUEUED.value
    assert created["celery_task_id"] == "celery-test-1"
    assert queue_recorder["enqueued"] == [created["id"]]

    list_resp = client.get("/api/jobs")
    assert list_resp.status_code == 200
    assert list_resp.json()["count"] == 1

    get_resp = client.get(f"/api/jobs/{created['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["label"] == "Generate initial draft"

    missing_resp = client.get(f"/api/jobs/{uuid.uuid4()}")
    assert missing_resp.status_code == 404


def test_cancel_and_retry_job_lifecycle(
    client: TestClient,
    db_session: Session,
    queue_recorder: dict[str, list[str]],
) -> None:
    create_resp = client.post(
        "/api/jobs",
        json={"job_type": "research_topic", "label": "Research LangGraph"},
    )
    job_id = create_resp.json()["id"]

    cancel_resp = client.post(f"/api/jobs/{job_id}/cancel")
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == JobStatus.CANCELLED.value
    assert queue_recorder["revoked"] == ["celery-test-1"]

    # Retrying a cancelled job re-enqueues it
    retry_resp = client.post(f"/api/jobs/{job_id}/retry")
    assert retry_resp.status_code == 200
    assert retry_resp.json()["status"] == JobStatus.QUEUED.value
    assert retry_resp.json()["celery_task_id"] == "celery-test-2"

    # Completed jobs cannot be cancelled or retried
    repo = JobRepository(db_session)
    job = repo.get(uuid.UUID(job_id))
    assert job is not None
    repo.mark_completed(job, result={"done": True})
    db_session.commit()

    assert client.post(f"/api/jobs/{job_id}/cancel").status_code == 409
    assert client.post(f"/api/jobs/{job_id}/retry").status_code == 409


def test_interrupted_job_recovery_and_broker_failure(db_session: Session) -> None:
    def _failing_enqueue(_job_id: uuid.UUID) -> str:
        raise RuntimeError("Redis connection refused")

    failing_service = JobService(db=db_session, enqueue_fn=_failing_enqueue)
    with pytest.raises(EchoError) as exc_info:
        failing_service.create_and_enqueue_job(
            job_type="discover_trends",
            label="Broker down test",
        )
    assert exc_info.value.code == "JOB_ENQUEUE_FAILED"
    assert exc_info.value.status_code == 503

    jobs = JobRepository(db_session).list_jobs()
    assert len(jobs) == 1
    assert jobs[0].status == JobStatus.FAILED.value

    # Simulate interrupted job recovery followed by successful retry
    jobs[0].status = JobStatus.RUNNING.value
    db_session.commit()

    recovered_service = JobService(
        db=db_session,
        enqueue_fn=lambda jid: f"recovered-{jid}",
    )
    recovered = recovered_service.recover_interrupted_jobs()
    assert len(recovered) == 1
    assert recovered[0].status == JobStatus.INTERRUPTED.value

    retried = recovered_service.retry_job(recovered[0].id)
    assert retried.status == JobStatus.QUEUED.value
