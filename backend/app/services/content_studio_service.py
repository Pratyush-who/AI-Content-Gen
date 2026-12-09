"""Content Studio service orchestrating the 11-step draft generation & evaluation pipeline."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.research_agent import ResearchAgent
from app.agents.schemas import ResearchInput, ResearchOutput, WriterInput, WriterOutput
from app.agents.writer_agent import WriterAgent
from app.ai.llm_service import LLMService
from app.core.errors import EchoError
from app.models.content import Draft, DraftEvidence, DraftVersion, Post
from app.services.confidence_engine import (
    ConfidenceEvaluationEngine,
    ConfidenceEvaluationResult,
    EvaluationContext,
)
from app.services.memory_service import MemoryService
from app.services.retrieval_service import HybridRetrievalService


class ContentStudioService:
    """Generates, evaluates, edits, and regenerates versioned drafts for human approval."""

    def __init__(
        self,
        *,
        db: Session,
        llm: LLMService,
        retrieval: HybridRetrievalService,
        memory: MemoryService,
        evaluator: ConfidenceEvaluationEngine | None = None,
    ) -> None:
        self.db = db
        self.llm = llm
        self.retrieval = retrieval
        self.memory = memory
        self.evaluator = evaluator or ConfidenceEvaluationEngine()
        self.research_agent = ResearchAgent(llm=llm)
        self.writer_agent = WriterAgent(llm=llm)

    def _gather_context(self, *, user_id: uuid.UUID, topic: str):
        # 2. Retrieve relevant structured memory & writing examples
        mem_ctx = self.memory.get_writer_context(user_id)
        voice_prefs = (
            mem_ctx.get("writing_style", [])
            + mem_ctx.get("tone_preferences", [])
            + mem_ctx.get("content_preferences", [])
        )
        approved_facts = (
            mem_ctx.get("user_approved_facts", [])
            + mem_ctx.get("active_projects", [])
        )
        rejected_patterns = mem_ctx.get("rejected_writing_patterns", [])

        writing_chunks = self.retrieval.retrieve(
            user_id=user_id,
            query=topic,
            top_k=3,
            source_types=["writing_examples"],
            use_reranker=True,
        )
        voice_examples = [c.content for c in writing_chunks]

        # 3. Retrieve historical posts
        hist_chunks = self.retrieval.retrieve(
            user_id=user_id,
            query=topic,
            top_k=5,
            source_types=["historical_posts", "published_content", "x_archive", "x_api"],
            use_reranker=True,
        )
        db_posts = list(
            self.db.scalars(
                select(Post.content).where(Post.user_id == user_id).limit(20)
            ).all()
        )
        prior_posts = list(dict.fromkeys([c.content for c in hist_chunks] + db_posts))

        # 5. Retrieve research documents for the topic
        research_chunks = self.retrieval.retrieve(
            user_id=user_id,
            query=topic,
            top_k=5,
            source_types=["research_documents", "uploaded_documents", "rss_feed", "web_page"],
            use_reranker=True,
        )
        source_excerpts = [
            {
                "title": c.document_title,
                "url": c.source_url or "",
                "excerpt": c.content,
            }
            for c in research_chunks
        ]

        return (
            voice_prefs,
            approved_facts,
            rejected_patterns,
            voice_examples,
            prior_posts,
            source_excerpts,
        )

    def generate_draft(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        post_type: str = "insight",
        num_candidates: int = 2,
        max_characters: int = 280,
    ) -> Draft:
        # Steps 2-5: Retrieve memory, examples, history, and research sources
        (
            voice_prefs,
            approved_facts,
            rejected_patterns,
            voice_examples,
            prior_posts,
            source_excerpts,
        ) = self._gather_context(user_id=user_id, topic=topic)

        # Steps 6-7: Extract and verify material claims via ResearchAgent
        research_out = self.research_agent.execute(
            ResearchInput(topic=topic, source_excerpts=source_excerpts)
        )
        assert isinstance(research_out, ResearchOutput)

        # Steps 8-9: Generate multiple candidate posts and evaluate each
        evaluated: list[tuple[WriterOutput, ConfidenceEvaluationResult]] = []
        for idx in range(max(1, min(4, num_candidates))):
            revision_hint = (
                f"Candidate angle #{idx + 1}: focus on a distinct concrete trade-off."
                if idx > 0
                else None
            )
            candidate = self.writer_agent.execute(
                WriterInput(
                    topic=topic,
                    research_summary=research_out.summary,
                    verified_claims=research_out.claims,
                    voice_preferences=voice_prefs,
                    voice_examples=voice_examples,
                    revision_notes=revision_hint,
                )
            )
            assert isinstance(candidate, WriterOutput)

            eval_res = self.evaluator.evaluate(
                EvaluationContext(
                    content=candidate.content,
                    topic=topic,
                    claims=research_out.claims,
                    prior_posts=prior_posts,
                    voice_preferences=voice_prefs,
                    rejected_patterns=rejected_patterns,
                    approved_facts=approved_facts,
                    max_characters=max_characters,
                )
            )
            evaluated.append((candidate, eval_res))

        # Step 10: Select best candidate (unblocked first, then highest confidence_score)
        best_writer, best_eval = max(
            evaluated,
            key=lambda pair: (not pair[1].is_blocked, pair[1].confidence_score),
        )

        # Persist Draft, DraftVersion, and DraftEvidence (never auto-publish)
        draft = Draft(
            user_id=user_id,
            title=best_writer.title[:255],
            topic=topic,
            post_type=post_type,
            status="blocked" if best_eval.is_blocked else "pending_review",
            metadata_json={"candidates_evaluated": len(evaluated)},
        )
        self.db.add(draft)
        self.db.flush()

        self._persist_version(
            draft=draft,
            version_number=1,
            content=best_writer.content,
            audience_context=best_writer.audience_context,
            claims=research_out.claims,
            eval_res=best_eval,
        )
        self.db.commit()
        self.db.refresh(draft)
        return draft

    def _persist_version(
        self,
        *,
        draft: Draft,
        version_number: int,
        content: str,
        audience_context: str,
        claims: list,
        eval_res: ConfidenceEvaluationResult,
    ) -> DraftVersion:
        breakdown_dict, gates_list = self.evaluator.to_storage_dicts(eval_res)
        version = DraftVersion(
            draft_id=draft.id,
            version_number=version_number,
            content=content,
            character_count=len(content),
            confidence_score=eval_res.confidence_score,
            score_breakdown_json=breakdown_dict,
            hard_gate_results_json=gates_list,
            evaluation_version=eval_res.prompt_version,
            is_blocked=eval_res.is_blocked,
            metadata_json={
                "evaluation_model": eval_res.evaluation_model,
                "prompt_version": eval_res.prompt_version,
                "band_label": eval_res.band_label,
                "audience_context": audience_context,
            },
        )
        self.db.add(version)
        self.db.flush()

        now = datetime.now(UTC)
        for claim in claims:
            domain = urlparse(claim.source_url).netloc if claim.source_url else None
            self.db.add(
                DraftEvidence(
                    draft_version_id=version.id,
                    claim=claim.claim,
                    source_url=claim.source_url,
                    source_title=claim.source_title,
                    publisher_domain=domain or None,
                    retrieved_at=now,
                    verification_status=claim.verification_status,
                    evidence_note=claim.evidence_note,
                )
            )

        draft.current_version_id = version.id
        draft.status = "blocked" if eval_res.is_blocked else "pending_review"
        self.db.flush()
        return version

    def get_draft(self, draft_id: uuid.UUID) -> Draft:
        draft = self.db.get(Draft, draft_id)
        if draft is None:
            raise EchoError(
                code="DRAFT_NOT_FOUND",
                message=f"Draft {draft_id} not found.",
                status_code=404,
            )
        return draft

    def list_drafts(
        self, *, user_id: uuid.UUID | None = None, status: str | None = None
    ) -> list[Draft]:
        stmt = select(Draft).order_by(Draft.updated_at.desc())
        if user_id is not None:
            stmt = stmt.where(Draft.user_id == user_id)
        if status is not None:
            stmt = stmt.where(Draft.status == status)
        return list(self.db.scalars(stmt).all())

    def edit_draft(
        self,
        *,
        draft_id: uuid.UUID,
        content: str,
        max_characters: int = 280,
    ) -> Draft:
        trimmed = content.strip()
        if not trimmed:
            raise EchoError(
                code="EMPTY_DRAFT_CONTENT",
                message="Edited draft content cannot be empty.",
                status_code=422,
            )

        draft = self.get_draft(draft_id)
        latest_num = max((v.version_number for v in draft.versions), default=0)
        current_ver = next(
            (v for v in draft.versions if v.id == draft.current_version_id),
            draft.versions[0] if draft.versions else None,
        )

        from app.agents.schemas import VerifiedClaim

        existing_claims = (
            [
                VerifiedClaim(
                    claim=ev.claim,
                    verification_status=ev.verification_status,
                    source_url=ev.source_url,
                    source_title=ev.source_title,
                    evidence_note=ev.evidence_note,
                )
                for ev in current_ver.evidence
            ]
            if current_ver
            else []
        )

        (
            voice_prefs,
            approved_facts,
            rejected_patterns,
            _,
            prior_posts,
            _,
        ) = self._gather_context(user_id=draft.user_id, topic=draft.topic)

        eval_res = self.evaluator.evaluate(
            EvaluationContext(
                content=trimmed,
                topic=draft.topic,
                claims=existing_claims,
                prior_posts=prior_posts,
                voice_preferences=voice_prefs,
                rejected_patterns=rejected_patterns,
                approved_facts=approved_facts,
                max_characters=max_characters,
            )
        )

        self._persist_version(
            draft=draft,
            version_number=latest_num + 1,
            content=trimmed,
            audience_context=(
                (current_ver.metadata_json or {}).get("audience_context", "")
                if current_ver
                else ""
            ),
            claims=existing_claims,
            eval_res=eval_res,
        )
        self.db.commit()
        self.db.refresh(draft)
        return draft

    def regenerate_draft(
        self,
        *,
        draft_id: uuid.UUID,
        max_characters: int = 280,
    ) -> Draft:
        draft = self.get_draft(draft_id)
        latest_num = max((v.version_number for v in draft.versions), default=0)
        (
            voice_prefs,
            approved_facts,
            rejected_patterns,
            voice_examples,
            prior_posts,
            source_excerpts,
        ) = self._gather_context(user_id=draft.user_id, topic=draft.topic)

        research_out = self.research_agent.execute(
            ResearchInput(topic=draft.topic, source_excerpts=source_excerpts)
        )
        assert isinstance(research_out, ResearchOutput)

        candidate = self.writer_agent.execute(
            WriterInput(
                topic=draft.topic,
                research_summary=research_out.summary,
                verified_claims=research_out.claims,
                voice_preferences=voice_prefs,
                voice_examples=voice_examples,
                revision_notes="Regenerate with a fresh angle.",
            )
        )
        assert isinstance(candidate, WriterOutput)

        eval_res = self.evaluator.evaluate(
            EvaluationContext(
                content=candidate.content,
                topic=draft.topic,
                claims=research_out.claims,
                prior_posts=prior_posts,
                voice_preferences=voice_prefs,
                rejected_patterns=rejected_patterns,
                approved_facts=approved_facts,
                max_characters=max_characters,
            )
        )
        self._persist_version(
            draft=draft,
            version_number=latest_num + 1,
            content=candidate.content,
            audience_context=candidate.audience_context,
            claims=research_out.claims,
            eval_res=eval_res,
        )
        self.db.commit()
        self.db.refresh(draft)
        return draft
