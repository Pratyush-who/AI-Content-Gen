"""Tests verifying all 17 SQLAlchemy 2 models, relationships, and Alembic metadata."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import (
    AgentExecution,
    Approval,
    BackgroundJob,
    Base,
    Document,
    DocumentChunk,
    Draft,
    DraftEvidence,
    DraftVersion,
    Embedding,
    IntegrationAccount,
    MemoryEntry,
    Post,
    PostMetricSnapshot,
    PublishingOperation,
    ResearchSource,
    ResearchTask,
    User,
)


def test_all_17_tables_registered_in_metadata() -> None:
    expected_tables = {
        "users",
        "integration_accounts",
        "posts",
        "post_metric_snapshots",
        "drafts",
        "draft_versions",
        "draft_evidence",
        "approvals",
        "publishing_operations",
        "research_tasks",
        "research_sources",
        "memory_entries",
        "documents",
        "document_chunks",
        "embeddings",
        "background_jobs",
        "agent_executions",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_persist_all_17_models_with_relationships(db_session: Session) -> None:
    now = datetime.now(UTC)

    user = User(handle="pratyush", display_name="Pratyush", preferences_json={"tone": "direct"})
    db_session.add(user)
    db_session.flush()

    account = IntegrationAccount(
        user_id=user.id,
        provider="x",
        account_handle="@pratyush",
        status="connected",
        scopes_json=["tweet.read", "tweet.write"],
    )
    post = Post(
        user_id=user.id,
        provider_post_id="1865000000001",
        content="Local-first AI with Postgres",
        published_at=now,
    )
    db_session.add_all([account, post])
    db_session.flush()

    snapshot = PostMetricSnapshot(
        post_id=post.id,
        provider_post_id=post.provider_post_id,
        captured_at=now,
        metrics_json={"impressions": 1200, "bookmarks": None},
        availability_json={"bookmarks": False},
    )

    draft = Draft(user_id=user.id, title="pgvector RAG", topic="RAG")
    db_session.add_all([snapshot, draft])
    db_session.flush()

    version = DraftVersion(
        draft_id=draft.id,
        version_number=1,
        content="pgvector keeps embeddings in Postgres.",
        character_count=38,
        confidence_score=91.0,
        score_breakdown_json={"factual": 92},
        hard_gate_results_json=[{"gate": "facts", "passed": True}],
    )
    db_session.add(version)
    db_session.flush()
    draft.current_version_id = version.id

    evidence = DraftEvidence(
        draft_version_id=version.id,
        claim="pgvector runs in Postgres.",
        source_url="https://github.com/pgvector/pgvector",
        source_title="pgvector",
        publisher_domain="github.com",
        retrieved_at=now,
        verification_status="supported",
        evidence_note="Official README",
    )
    approval = Approval(
        draft_version_id=version.id,
        approved_by_user_id=user.id,
        approved_at=now,
    )
    db_session.add_all([evidence, approval])
    db_session.flush()

    pub_op = PublishingOperation(
        draft_version_id=version.id,
        approval_id=approval.id,
        idempotency_key="idem-test-1",
        status="published",
        attempt_count=1,
        is_mock=True,
    )
    research = ResearchTask(
        user_id=user.id,
        query="pgvector HNSW",
        status="completed",
        claims_json=[{"claim": "No training step required"}],
    )
    memory = MemoryEntry(
        user_id=user.id,
        category="writing_preference",
        title="Concise tone",
        content="Avoid hype.",
    )
    document = Document(
        user_id=user.id,
        source_type="x_archive",
        title="Archive import",
        normalized_content="Sample archived post text.",
    )
    job = BackgroundJob(
        user_id=user.id,
        job_type="generate_drafts",
        label="Generate draft",
        status="running",
    )
    db_session.add_all([pub_op, research, memory, document, job])
    db_session.flush()

    source = ResearchSource(
        research_task_id=research.id,
        source_url="https://github.com/pgvector/pgvector",
        title="pgvector docs",
        retrieved_at=now,
        reliability="high",
    )
    chunk = DocumentChunk(
        document_id=document.id,
        chunk_index=0,
        content="Sample archived post text.",
        token_count=5,
    )
    execution = AgentExecution(
        job_id=job.id,
        agent_name="writer",
        workflow_node="generate_drafts",
        status="completed",
    )
    db_session.add_all([source, chunk, execution])
    db_session.flush()

    embedding = Embedding(
        chunk_id=chunk.id,
        model_name="text-embedding-3-small",
        dimensions=3,
        vector=[0.1, 0.2, 0.3],
    )
    db_session.add(embedding)
    db_session.commit()

    assert db_session.get(User, user.id) is not None
    assert pub_op.approval_id == approval.id
    assert embedding.chunk_id == chunk.id
    assert execution.job_id == job.id
