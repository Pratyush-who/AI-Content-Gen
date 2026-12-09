"""Pytest fixtures for Project Echo backend tests."""

from __future__ import annotations

import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_job_service
from app.core.database import get_db
from app.main import create_app
from app.models import Base
from app.services.job_service import JobService


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def queue_recorder() -> dict[str, list[str]]:
    return {"enqueued": [], "revoked": []}


@pytest.fixture()
def client(
    db_session: Session, queue_recorder: dict[str, list[str]]
) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _fake_enqueue(job_id: uuid.UUID) -> str:
        task_id = f"celery-test-{len(queue_recorder['enqueued']) + 1}"
        queue_recorder["enqueued"].append(str(job_id))
        return task_id

    def _fake_revoke(task_id: str) -> None:
        queue_recorder["revoked"].append(task_id)

    def _override_job_service() -> JobService:
        return JobService(
            db=db_session,
            enqueue_fn=_fake_enqueue,
            revoke_fn=_fake_revoke,
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_job_service] = _override_job_service

    with TestClient(app) as test_client:
        yield test_client
