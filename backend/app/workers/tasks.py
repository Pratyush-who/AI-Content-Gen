"""Celery task entrypoints with durable PostgreSQL state transitions."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.ai.factory import build_embedding_provider, build_llm_service
from app.core.database import SessionLocal
from app.models.jobs import JobStatus
from app.repositories.job_repository import JobRepository
from app.services.analytics_service import AnalyticsService
from app.services.content_studio_service import ContentStudioService
from app.services.memory_service import MemoryService
from app.services.retrieval_service import HybridRetrievalService
from app.services.trend_service import TrendAndResearchService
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
            repo.update_progress(job, 35)
            db.commit()

            result: dict[str, Any] = {
                "job_type": job.job_type,
                "label": job.label,
                "status": "completed",
            }
            payload = dict(job.payload_json or {})

            if job.user_id is not None:
                embedder = build_embedding_provider()
                llm = build_llm_service()
                retrieval = HybridRetrievalService(db=db, embedding_provider=embedder)

                if job.job_type == "research_topic":
                    query = str(payload.get("query") or job.label)
                    task = TrendAndResearchService(
                        db=db, llm=llm, retrieval=retrieval
                    ).run_research(user_id=job.user_id, query=query)
                    result["research_task_id"] = str(task.id)
                elif job.job_type == "discover_trends":
                    trends = TrendAndResearchService(
                        db=db, llm=llm, retrieval=retrieval
                    ).discover_trends(user_id=job.user_id)
                    result["trend_count"] = len(trends)
                elif job.job_type == "generate_drafts":
                    topic = str(payload.get("topic") or "Local-first AI architecture")
                    draft = ContentStudioService(
                        db=db,
                        llm=llm,
                        retrieval=retrieval,
                        memory=MemoryService(db=db),
                    ).generate_draft(user_id=job.user_id, topic=topic)
                    result["draft_id"] = str(draft.id)
                elif job.job_type == "analyze_performance":
                    overview = AnalyticsService(db=db).get_overview(user_id=job.user_id)
                    result["total_posts"] = overview["summary"]["total_posts"]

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
