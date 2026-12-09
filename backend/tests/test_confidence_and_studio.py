"""Tests for ConfidenceEvaluationEngine, 9 hard gates, and ContentStudioService."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agents.schemas import VerifiedClaim
from app.ai.embeddings import DeterministicLocalEmbeddingProvider
from app.ai.llm_service import LLMConfig, LLMService, MockLLMProvider
from app.api.dependencies import get_llm_service
from app.main import create_app
from app.models import User
from app.services.confidence_engine import (
    ConfidenceEvaluationEngine,
    EvaluationContext,
    get_score_band_label,
)
from app.services.content_studio_service import ContentStudioService
from app.services.memory_service import MemoryService
from app.services.rag_pipeline import DocumentPipelineService
from app.services.retrieval_service import HybridRetrievalService


def test_weighted_formula_and_score_bands() -> None:
    assert get_score_band_label(95) == "Strong candidate"
    assert get_score_band_label(84) == "Good candidate"
    assert get_score_band_label(73) == "Needs improvement"
    assert get_score_band_label(62) == "Weak candidate"

    engine = ConfidenceEvaluationEngine()
    res = engine.evaluate(
        EvaluationContext(
            content="pgvector stores embeddings inside PostgreSQL ACID transactions.",
            topic="pgvector PostgreSQL",
            claims=[
                VerifiedClaim(
                    claim="pgvector stores embeddings inside PostgreSQL.",
                    verification_status="supported",
                    source_url="https://github.com/pgvector/pgvector",
                    source_title="pgvector README",
                    evidence_note="Confirmed in official docs.",
                )
            ],
            prior_posts=["Something completely different about Celery workers."],
            voice_preferences=["Short technical tone"],
            rejected_patterns=["game-changer"],
            approved_facts=[],
        )
    )
    expected = round(
        0.30 * res.dimensions["factual_accuracy"].score
        + 0.20 * res.dimensions["relevance"].score
        + 0.20 * res.dimensions["authenticity"].score
        + 0.15 * res.dimensions["originality"].score
        + 0.15 * res.dimensions["clarity"].score,
        2,
    )
    assert res.confidence_score == expected
    assert res.is_blocked is False
    assert len(res.hard_gates) == 9
    assert all(d.explanation for d in res.dimensions.values())


def test_hard_gates_block_even_with_high_numeric_score() -> None:
    engine = ConfidenceEvaluationEngine()

    # 1. Unsupported claim blocks
    res_unverified = engine.evaluate(
        EvaluationContext(
            content="pgvector PostgreSQL reduces latency by 80%.",
            topic="pgvector PostgreSQL",
            claims=[
                VerifiedClaim(
                    claim="Reduces latency by 80%.",
                    verification_status="unverified",
                    evidence_note="No source.",
                )
            ],
            prior_posts=[],
            voice_preferences=[],
            rejected_patterns=[],
            approved_facts=[],
        )
    )
    assert res_unverified.is_blocked is True

    # 2. Privacy violation blocks
    res_privacy = engine.evaluate(
        EvaluationContext(
            content="Contact me at private.user@example.com for the key.",
            topic="contact",
            claims=[],
            prior_posts=[],
            voice_preferences=[],
            rejected_patterns=[],
            approved_facts=[],
        )
    )
    assert res_privacy.is_blocked is True

    # 3. Duplicate content blocks
    prior = "pgvector keeps embeddings inside your Postgres database."
    res_dup = engine.evaluate(
        EvaluationContext(
            content=prior,
            topic="pgvector",
            claims=[],
            prior_posts=[prior],
            voice_preferences=[],
            rejected_patterns=[],
            approved_facts=[],
            similarity_block_threshold=0.85,
        )
    )
    assert res_dup.is_blocked is True

    # 4. Character limit blocks
    res_len = engine.evaluate(
        EvaluationContext(
            content="a" * 300,
            topic="limit",
            claims=[],
            prior_posts=[],
            voice_preferences=[],
            rejected_patterns=[],
            approved_facts=[],
            max_characters=280,
        )
    )
    assert res_len.is_blocked is True


def test_content_studio_11_step_pipeline_and_versioned_edits(
    db_session: Session,
) -> None:
    user = User(handle="studio_user", display_name="Studio User")
    db_session.add(user)
    db_session.commit()

    embedder = DeterministicLocalEmbeddingProvider(dimensions=128)
    pipeline = DocumentPipelineService(db_session, embedder)
    pipeline.ingest_document(
        user_id=user.id,
        source_type="research_documents",
        title="pgvector Docs",
        raw_content="pgvector supports ACID transactions in PostgreSQL.",
        source_url="https://github.com/pgvector/pgvector",
    )

    memory = MemoryService(db_session)
    memory.create_entry(
        user_id=user.id,
        category="writing_style",
        title="Direct",
        content="Short technical sentences.",
    )

    def studio_responder(_s: str, _u: str, schema: dict) -> dict:
        if schema.get("title") == "ResearchOutput":
            return {
                "summary": "pgvector supports ACID transactions in PostgreSQL.",
                "claims": [
                    {
                        "claim": "pgvector supports ACID transactions.",
                        "verification_status": "supported",
                        "source_url": "https://github.com/pgvector/pgvector",
                        "source_title": "pgvector Docs",
                        "evidence_note": "Confirmed in docs.",
                    }
                ],
            }
        if schema.get("title") == "WriterOutput":
            return {
                "title": "Postgres + pgvector",
                "content": "pgvector keeps embeddings inside PostgreSQL ACID transactions.",
                "audience_context": "Backend engineers",
                "used_claims": ["pgvector supports ACID transactions."],
            }
        return {}

    llm = LLMService(provider=MockLLMProvider(studio_responder), config=LLMConfig())
    studio = ContentStudioService(
        db=db_session,
        llm=llm,
        retrieval=HybridRetrievalService(db_session, embedder),
        memory=memory,
    )

    draft = studio.generate_draft(
        user_id=user.id,
        topic="pgvector PostgreSQL",
        num_candidates=2,
    )
    assert draft.status == "pending_review"
    assert len(draft.versions) == 1
    assert draft.versions[0].version_number == 1
    assert draft.versions[0].confidence_score >= 80

    # Editing creates immutable version 2
    edited = studio.edit_draft(
        draft_id=draft.id,
        content="pgvector keeps embeddings in PostgreSQL.",
    )
    assert len(edited.versions) == 2
    assert edited.versions[0].version_number == 2
    assert edited.current_version_id == edited.versions[0].id

    # Regenerating creates version 3
    regen = studio.regenerate_draft(draft_id=draft.id)
    assert len(regen.versions) == 3
    assert regen.versions[0].version_number == 3


def test_drafts_api_routes(client: TestClient, db_session: Session) -> None:
    user = User(handle="draft_api_user", display_name="Draft API User")
    db_session.add(user)
    db_session.commit()

    def api_responder(_s: str, _u: str, schema: dict) -> dict:
        if schema.get("title") == "ResearchOutput":
            return {"summary": "Summary", "claims": []}
        if schema.get("title") == "WriterOutput":
            return {
                "title": "API Draft",
                "content": "Concise technical post about local-first AI.",
                "audience_context": "Engineers",
                "used_claims": [],
            }
        return {}

    app = create_app()
    # Reuse client's existing db override by overriding get_llm_service on client.app
    client.app.dependency_overrides[get_llm_service] = lambda: LLMService(  # type: ignore[attr-defined]
        provider=MockLLMProvider(api_responder), config=LLMConfig()
    )
    del app

    gen_resp = client.post(
        "/api/drafts/generate",
        json={"user_id": str(user.id), "topic": "local-first AI"},
    )
    assert gen_resp.status_code == 201
    draft_id = gen_resp.json()["id"]
    assert gen_resp.json()["status"] == "pending_review"

    edit_resp = client.post(
        f"/api/drafts/{draft_id}/edit",
        json={"content": "Updated concise local-first AI post."},
    )
    assert edit_resp.status_code == 200
    assert len(edit_resp.json()["versions"]) == 2

    versions_resp = client.get(f"/api/drafts/{draft_id}/versions")
    assert versions_resp.status_code == 200
    assert len(versions_resp.json()) == 2
