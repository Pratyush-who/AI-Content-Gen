"""Unit tests for provider-independent LLMService, agent permissions, and LangGraph workflow."""

from __future__ import annotations

import uuid

import httpx
import pytest
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import (
    ActivityAgent,
    AgentRole,
    AnalyticsAgent,
    MemoryAgent,
    QualityAgent,
    ResearchAgent,
    ToolPermissionError,
    ToolRegistry,
    TrendDiscoveryAgent,
    WriterAgent,
)
from app.agents.schemas import (
    ActivityInput,
    AnalyticsInput,
    MemoryInput,
    QualityInput,
    ResearchInput,
    TrendInput,
    WriterInput,
)
from app.ai.llm_service import LLMConfig, LLMService, MockLLMProvider
from app.core.errors import EchoError
from app.models import AgentExecution, BackgroundJob
from app.workflows import WorkflowInput, run_content_workflow


def _schema_responder(system_prompt: str, user_prompt: str, schema: dict) -> dict:
    title = schema.get("title", "")
    if title == "ActivityOutput":
        return {
            "posting_cadence_summary": "3 posts/week",
            "dominant_topics": ["Postgres", "LangGraph"],
            "tone_observations": ["Direct", "Technical"],
        }
    if title == "TrendOutput":
        return {
            "trends": [
                {
                    "topic": "pgvector HNSW",
                    "category": "AI Infra",
                    "relevance_score": 92,
                    "rationale": "High developer interest",
                }
            ]
        }
    if title == "ResearchOutput":
        return {
            "summary": "pgvector runs inside PostgreSQL transactions.",
            "claims": [
                {
                    "claim": "pgvector supports ACID transactions.",
                    "verification_status": "supported",
                    "source_url": "https://github.com/pgvector/pgvector",
                    "source_title": "pgvector README",
                    "evidence_note": "Verified in docs.",
                }
            ],
        }
    if title == "WriterOutput":
        return {
            "title": "Postgres + pgvector",
            "content": "pgvector keeps embeddings inside your Postgres ACID boundary.",
            "audience_context": "Backend engineers",
            "used_claims": ["pgvector supports ACID transactions."],
        }
    if title == "AnalyticsOutput":
        return {
            "summary": "Insight posts lead engagement.",
            "best_post_type": "insight",
            "recommendations": ["Focus on concrete trade-offs."],
        }
    if title == "MemoryOutput":
        return {
            "candidates": [
                {
                    "category": "writing_preference",
                    "title": "Concise technical tone",
                    "content": "Prefer short sentences.",
                }
            ]
        }
    if title == "QualityOutput":
        return {
            "factual_score": 92,
            "relevance_score": 90,
            "voice_score": 88,
            "originality_score": 86,
            "clarity_score": 94,
            "unsupported_claims": [],
            "hard_gate_passed": True,
            "hard_gate_reasons": [],
            "revision_notes": None,
        }
    return {}


def test_llm_service_retries_and_tracks_usage() -> None:
    calls = {"count": 0}

    def flaky_responder(sys_p: str, usr_p: str, schema: dict) -> dict:
        calls["count"] += 1
        if calls["count"] == 1:
            return {"invalid": "missing required fields"}
        return _schema_responder(sys_p, usr_p, schema)

    llm = LLMService(
        provider=MockLLMProvider(flaky_responder),
        config=LLMConfig(max_retries=2),
    )
    res = llm.generate_structured(
        system_prompt="test",
        user_prompt="analyze",
        schema=ActivityAgent.execute.__annotations__["return"]
        if False
        else __import__("app.agents.schemas", fromlist=["ActivityOutput"]).ActivityOutput,
    )
    assert calls["count"] == 2
    assert res.usage.total_tokens > 0
    assert res.usage.estimated_cost_usd is None


def test_llm_service_timeout_raises_echo_error() -> None:
    def timeout_responder(_s: str, _u: str, _schema: dict) -> dict:
        raise httpx.ReadTimeout("timed out")

    llm = LLMService(
        provider=MockLLMProvider(timeout_responder),
        config=LLMConfig(max_retries=1, timeout_seconds=1.0),
    )
    from app.agents.schemas import ActivityOutput

    with pytest.raises(EchoError) as exc_info:
        llm.generate_structured(
            system_prompt="s",
            user_prompt="u",
            schema=ActivityOutput,
        )
    assert exc_info.value.code == "LLM_TIMEOUT"
    assert exc_info.value.status_code == 504


def test_agent_tool_permissions_block_publishing() -> None:
    registry = ToolRegistry()
    registry.register("publish_to_x", lambda **_kw: "SHOULD_NEVER_RUN")
    registry.register("read_posts", lambda **_kw: ["post 1"])

    # Every agent role must be blocked from publish_to_x
    for role in AgentRole:
        with pytest.raises(ToolPermissionError) as exc_info:
            registry.invoke(role, "publish_to_x")
        assert exc_info.value.status_code == 403

    # Allowed tool succeeds
    assert registry.invoke(AgentRole.ACTIVITY, "read_posts") == ["post 1"]


def test_all_7_agents_return_structured_outputs() -> None:
    llm = LLMService(provider=MockLLMProvider(_schema_responder), config=LLMConfig())

    assert ActivityAgent(llm=llm).execute(ActivityInput(account_handle="@u")).dominant_topics
    assert TrendDiscoveryAgent(llm=llm).execute(TrendInput()).trends
    assert ResearchAgent(llm=llm).execute(ResearchInput(topic="pgvector")).claims
    assert WriterAgent(llm=llm).execute(
        WriterInput(topic="pgvector", research_summary="summary")
    ).content
    assert AnalyticsAgent(llm=llm).execute(AnalyticsInput()).best_post_type == "insight"
    assert MemoryAgent(llm=llm).execute(MemoryInput()).candidates
    q_out = QualityAgent(llm=llm).execute(
        QualityInput(draft_content="Short valid draft.", max_characters=280)
    )
    assert q_out.hard_gate_passed is True

    # Deterministic length hard gate overrides LLM pass
    too_long = QualityAgent(llm=llm).execute(
        QualityInput(draft_content="x" * 300, max_characters=280)
    )
    assert too_long.hard_gate_passed is False


def test_langgraph_workflow_parallel_branches_checkpoints_and_db_traces(
    db_session: Session,
) -> None:
    job = BackgroundJob(
        job_type="generate_drafts",
        label="LangGraph test",
        status="running",
    )
    db_session.add(job)
    db_session.commit()

    llm = LLMService(provider=MockLLMProvider(_schema_responder), config=LLMConfig())
    checkpointer = MemorySaver()
    thread_id = "test-thread-1"

    output = run_content_workflow(
        workflow_input=WorkflowInput(
            user_id=uuid.uuid4(),
            job_id=job.id,
            topic="pgvector ACID RAG",
            max_iterations=2,
        ),
        llm=llm,
        db=db_session,
        checkpointer=checkpointer,
        thread_id=thread_id,
    )

    assert output.status == "awaiting_approval"
    assert output.hard_gate_passed is True
    assert output.iterations_run == 1
    assert "research_branch" in output.node_traces
    assert "voice_memory_branch" in output.node_traces
    assert "persist_for_approval" in output.node_traces

    # Verify persistent checkpoint exists
    saved_ckpt = checkpointer.get({"configurable": {"thread_id": thread_id}})
    assert saved_ckpt is not None

    # Verify AgentExecution rows persisted in PostgreSQL/DB
    executions = db_session.scalars(
        select(AgentExecution).where(AgentExecution.job_id == job.id)
    ).all()
    assert len(executions) == 4
    assert all(e.status == "completed" for e in executions)


def test_langgraph_workflow_respects_max_iterations_when_blocked() -> None:
    def always_blocked_responder(sys_p: str, usr_p: str, schema: dict) -> dict:
        if schema.get("title") == "QualityOutput":
            return {
                "factual_score": 40,
                "relevance_score": 80,
                "voice_score": 80,
                "originality_score": 80,
                "clarity_score": 80,
                "unsupported_claims": ["Unverified stat"],
                "hard_gate_passed": False,
                "hard_gate_reasons": ["Unsupported factual claim"],
                "revision_notes": "Remove unverified stat.",
            }
        return _schema_responder(sys_p, usr_p, schema)

    llm = LLMService(
        provider=MockLLMProvider(always_blocked_responder), config=LLMConfig()
    )
    output = run_content_workflow(
        workflow_input=WorkflowInput(
            user_id=uuid.uuid4(),
            topic="Blocked topic",
            max_iterations=2,
        ),
        llm=llm,
    )
    assert output.status == "blocked"
    assert output.iterations_run == 2
    assert output.hard_gate_passed is False


def test_langgraph_workflow_handles_agent_failure(db_session: Session) -> None:
    job = BackgroundJob(
        job_type="generate_drafts",
        label="Failure test",
        status="running",
    )
    db_session.add(job)
    db_session.commit()

    def failing_writer_responder(sys_p: str, usr_p: str, schema: dict) -> dict:
        if schema.get("title") == "WriterOutput":
            raise RuntimeError("Simulated writer crash")
        return _schema_responder(sys_p, usr_p, schema)

    llm = LLMService(
        provider=MockLLMProvider(failing_writer_responder), config=LLMConfig()
    )
    output = run_content_workflow(
        workflow_input=WorkflowInput(
            user_id=uuid.uuid4(),
            job_id=job.id,
            topic="Failure topic",
        ),
        llm=llm,
        db=db_session,
    )
    assert output.status == "failed"
    assert any("write_draft" in err for err in output.errors)

    failed_execs = db_session.scalars(
        select(AgentExecution).where(
            AgentExecution.job_id == job.id, AgentExecution.status == "failed"
        )
    ).all()
    assert len(failed_execs) == 1
