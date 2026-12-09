"""Tests for RAG document pipeline, hybrid retrieval evaluation, and Memory CRUD/review."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.embeddings import DeterministicLocalEmbeddingProvider
from app.models import User
from app.services.memory_service import MemoryService
from app.services.rag_pipeline import DocumentPipelineService
from app.services.retrieval_service import HybridRetrievalService


def test_document_pipeline_chunking_metadata_and_deduplication(
    db_session: Session,
) -> None:
    user = User(handle="rag_user", display_name="RAG User")
    db_session.add(user)
    db_session.commit()

    embedder = DeterministicLocalEmbeddingProvider(dimensions=128)
    pipeline = DocumentPipelineService(db_session, embedder)

    long_html = "<p>" + " ".join([f"word{i}" for i in range(250)]) + "</p>"
    res1 = pipeline.ingest_document(
        user_id=user.id,
        source_type="research_documents",
        title="Long Research Doc",
        raw_content=long_html,
        source_url="https://example.com/doc",
        author_or_publisher="example.com",
        chunk_words=100,
        overlap_words=20,
    )
    assert res1.deduplicated is False
    assert res1.chunks_created == 3
    assert res1.embeddings_created == 3

    # Identical cleaned content is deduplicated
    res2 = pipeline.ingest_document(
        user_id=user.id,
        source_type="research_documents",
        title="Long Research Doc Copy",
        raw_content=long_html,
    )
    assert res2.deduplicated is True
    assert res2.chunks_created == 0


def test_retrieval_evaluation_dataset_recall_and_filtering(
    db_session: Session,
) -> None:
    user = User(handle="eval_user", display_name="Eval User")
    db_session.add(user)
    db_session.commit()

    dataset_path = Path(__file__).parent / "eval_dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    embedder = DeterministicLocalEmbeddingProvider(dimensions=256)
    pipeline = DocumentPipelineService(db_session, embedder)
    retrieval = HybridRetrievalService(db_session, embedder)

    for doc in dataset["documents"]:
        pipeline.ingest_document(
            user_id=user.id,
            source_type=doc["source_type"],
            title=doc["title"],
            raw_content=doc["content"],
        )

    hits_at_3 = 0
    for q in dataset["queries"]:
        results = retrieval.retrieve(
            user_id=user.id,
            query=q["question"],
            top_k=3,
            use_reranker=True,
        )
        titles = [r.document_title for r in results]
        if q["expected_title"] in titles:
            hits_at_3 += 1

    recall_at_3 = hits_at_3 / len(dataset["queries"])
    assert recall_at_3 >= 0.85

    # Metadata filtering test: restrict to research_documents only
    filtered = retrieval.retrieve(
        user_id=user.id,
        query="HNSW pgvector",
        top_k=5,
        source_types=["research_documents"],
    )
    assert len(filtered) == 1
    assert filtered[0].source_type == "research_documents"


def test_memory_crud_proposal_approval_rejection_and_api(
    client: TestClient, db_session: Session
) -> None:
    user = User(handle="mem_user", display_name="Mem User")
    db_session.add(user)
    db_session.commit()

    # Create an approved writing_style entry directly
    create_resp = client.post(
        "/api/memory",
        json={
            "user_id": str(user.id),
            "category": "writing_style",
            "title": "Short sentences",
            "content": "Keep technical posts crisp and direct.",
            "proposed": False,
        },
    )
    assert create_resp.status_code == 201
    approved_id = create_resp.json()["id"]
    assert create_resp.json()["is_active"] is True

    # Agent proposes a candidate entry -> inactive until user approves
    prop_resp = client.post(
        "/api/memory",
        json={
            "user_id": str(user.id),
            "category": "active_projects",
            "title": "Project Echo",
            "content": "Local-first X assistant.",
            "source": "memory_agent",
            "proposed": True,
        },
    )
    assert prop_resp.status_code == 201
    proposed_id = prop_resp.json()["id"]
    assert prop_resp.json()["is_active"] is False
    assert prop_resp.json()["metadata_json"]["review_status"] == "pending_review"

    # Writer context excludes unapproved proposals
    mem_svc = MemoryService(db_session)
    ctx_before = mem_svc.get_writer_context(user.id)
    assert len(ctx_before["writing_style"]) == 1
    assert len(ctx_before["active_projects"]) == 0

    # User edits and approves the proposal
    patch_resp = client.patch(
        f"/api/memory/{proposed_id}",
        json={"content": "Local-first confidence-gated X assistant."},
    )
    assert patch_resp.status_code == 200

    approve_resp = client.post(f"/api/memory/{proposed_id}/approve")
    assert approve_resp.status_code == 200
    assert approve_resp.json()["is_active"] is True
    assert approve_resp.json()["metadata_json"]["review_status"] == "approved"

    ctx_after = mem_svc.get_writer_context(user.id)
    assert len(ctx_after["active_projects"]) == 1

    # Rejecting deactivates entry
    reject_resp = client.post(f"/api/memory/{approved_id}/reject")
    assert reject_resp.status_code == 200
    assert reject_resp.json()["is_active"] is False
    assert reject_resp.json()["metadata_json"]["review_status"] == "rejected"

    # Delete entry
    del_resp = client.delete(f"/api/memory/{approved_id}")
    assert del_resp.status_code == 204


def test_document_upload_and_retrieval_api_routes(
    client: TestClient, db_session: Session
) -> None:
    user = User(handle="api_rag", display_name="API RAG")
    db_session.add(user)
    db_session.commit()

    up_resp = client.post(
        "/api/documents/upload",
        json={
            "user_id": str(user.id),
            "source_type": "project_descriptions",
            "title": "Echo Pipeline",
            "content": (
                "Echo uses hybrid retrieval combining pgvector cosine similarity "
                "and PostgreSQL FTS."
            ),
        },
    )
    assert up_resp.status_code == 201
    assert up_resp.json()["chunks_created"] == 1
    assert up_resp.json()["embeddings_created"] == 1

    q_resp = client.post(
        "/api/retrieval/query",
        json={
            "user_id": str(user.id),
            "query": "How does Echo hybrid retrieval work?",
            "top_k": 3,
            "use_reranker": True,
        },
    )
    assert q_resp.status_code == 200
    assert q_resp.json()["count"] == 1
    assert q_resp.json()["items"][0]["document_title"] == "Echo Pipeline"
