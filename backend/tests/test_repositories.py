"""Tests for repository layer operations."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import DraftVersion, JobStatus
from app.repositories.content_repository import DraftRepository, UserRepository
from app.repositories.job_repository import JobRepository


def test_user_and_draft_repositories(db_session: Session) -> None:
    user_repo = UserRepository(db_session)
    draft_repo = DraftRepository(db_session)

    user = user_repo.add(
        user_repo.model(handle="creator", display_name="Creator")
    )
    db_session.flush()
    assert user_repo.get_by_handle("creator") is not None

    from app.models import Draft

    draft = draft_repo.add(
        Draft(user_id=user.id, title="Repo test", topic="Testing")
    )
    version = DraftVersion(
        draft_id=draft.id,
        version_number=1,
        content="Hello Echo",
        character_count=10,
        confidence_score=85.0,
    )
    draft_repo.add_version(draft, version)
    db_session.commit()

    fetched = draft_repo.list_by_user(user.id)
    assert len(fetched) == 1
    assert fetched[0].current_version_id == version.id


def test_job_repository_recovery_marks_stale_jobs_interrupted(db_session: Session) -> None:
    repo = JobRepository(db_session)
    running_job = repo.create_job(job_type="research_topic", label="Stale running")
    repo.mark_running(running_job)
    queued_job = repo.create_job(job_type="discover_trends", label="Stale queued")
    repo.mark_queued(queued_job, celery_task_id="task-123")
    completed_job = repo.create_job(job_type="analyze_performance", label="Done")
    repo.mark_completed(completed_job, result={"ok": True})
    db_session.commit()

    recovered = repo.mark_interrupted_jobs()
    db_session.commit()

    recovered_ids = {j.id for j in recovered}
    assert running_job.id in recovered_ids
    assert queued_job.id in recovered_ids
    assert completed_job.id not in recovered_ids
    assert db_session.get(type(running_job), running_job.id).status == JobStatus.INTERRUPTED.value
    assert db_session.get(type(completed_job), completed_job.id).status == JobStatus.COMPLETED.value
