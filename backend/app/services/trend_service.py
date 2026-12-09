"""Trend discovery and research task orchestration using permitted ingested sources."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.research_agent import ResearchAgent
from app.agents.schemas import ResearchInput, ResearchOutput
from app.ai.llm_service import LLMService
from app.core.errors import EchoError
from app.models.knowledge import Document, ResearchSource, ResearchTask
from app.services.retrieval_service import HybridRetrievalService


class TrendAndResearchService:
    """Discovers grouped topic trends from permitted sources and runs ResearchTasks."""

    def __init__(
        self,
        *,
        db: Session,
        llm: LLMService,
        retrieval: HybridRetrievalService,
    ) -> None:
        self.db = db
        self.llm = llm
        self.retrieval = retrieval
        self.research_agent = ResearchAgent(llm=llm)

    def discover_trends(self, *, user_id: uuid.UUID) -> list[dict[str, Any]]:
        """Group permitted ingested sources into trend items with provenance and rationale."""
        allowed_types = {
            "rss_feed",
            "web_page",
            "announcement",
            "github",
            "research_documents",
            "uploaded_documents",
        }
        docs = list(
            self.db.scalars(
                select(Document)
                .where(
                    Document.user_id == user_id,
                    Document.source_type.in_(allowed_types),
                )
                .order_by(Document.created_at.desc())
                .limit(30)
            ).all()
        )

        # Group related documents by primary publisher/topic bucket
        groups: dict[str, list[Document]] = {}
        for doc in docs:
            bucket = doc.author_or_publisher or doc.source_type
            groups.setdefault(bucket, []).append(doc)

        trends: list[dict[str, Any]] = []
        for idx, (bucket, items) in enumerate(groups.items()):
            lead = items[0]
            pub_dates = [
                (d.metadata_json or {}).get("published_at") or d.created_at.isoformat()
                for d in items
            ]
            sources = [
                {
                    "title": d.title,
                    "url": d.source_url,
                    "publisher": d.author_or_publisher or d.source_type,
                    "published_at": (d.metadata_json or {}).get("published_at")
                    or d.created_at.isoformat(),
                }
                for d in items
            ]
            quality = "high" if any(d.source_url for d in items) else "medium"
            trends.append(
                {
                    "id": f"trend_{idx + 1}_{bucket}",
                    "topic": lead.title,
                    "category": lead.source_type.replace("_", " ").title(),
                    "source_count": len(items),
                    "source_quality": quality,
                    "why_trending": (
                        f"Grouped {len(items)} permitted source(s) from {bucket} "
                        f"matching recent workspace focus."
                    ),
                    "publication_dates": pub_dates,
                    "sources": sources,
                    "detected_at": datetime.now(UTC).isoformat(),
                }
            )
        return trends

    def list_research_tasks(self, *, user_id: uuid.UUID) -> list[ResearchTask]:
        stmt = (
            select(ResearchTask)
            .where(ResearchTask.user_id == user_id)
            .order_by(ResearchTask.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def run_research(self, *, user_id: uuid.UUID, query: str) -> ResearchTask:
        chunks = self.retrieval.retrieve(
            user_id=user_id,
            query=query,
            top_k=5,
            use_reranker=True,
        )
        excerpts = [
            {
                "title": c.document_title,
                "url": c.source_url or "",
                "excerpt": c.content,
            }
            for c in chunks
        ]

        out = self.research_agent.execute(
            ResearchInput(topic=query, source_excerpts=excerpts)
        )
        assert isinstance(out, ResearchOutput)

        task = ResearchTask(
            user_id=user_id,
            query=query.strip(),
            status="completed",
            summary=out.summary,
            saved_to_knowledge_base=False,
            claims_json=[c.model_dump() for c in out.claims],
        )
        self.db.add(task)
        self.db.flush()

        now = datetime.now(UTC)
        for c in chunks:
            self.db.add(
                ResearchSource(
                    research_task_id=task.id,
                    source_type=c.source_type,
                    source_url=c.source_url or "internal://knowledge-base",
                    title=c.document_title,
                    publisher_domain=c.metadata.get("author_or_publisher"),
                    retrieved_at=now,
                    reliability="high" if c.source_url else "medium",
                    normalized_content=c.content,
                )
            )

        self.db.commit()
        self.db.refresh(task)
        return task

    def toggle_save_research(self, *, task_id: uuid.UUID) -> ResearchTask:
        task = self.db.get(ResearchTask, task_id)
        if task is None:
            raise EchoError(
                code="RESEARCH_TASK_NOT_FOUND",
                message=f"Research task {task_id} not found.",
                status_code=404,
            )
        task.saved_to_knowledge_base = not task.saved_to_knowledge_base
        self.db.commit()
        self.db.refresh(task)
        return task
