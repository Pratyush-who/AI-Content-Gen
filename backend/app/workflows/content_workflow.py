"""Bounded LangGraph StateGraph for research, drafting, and quality evaluation."""

from __future__ import annotations

import uuid
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.activity_agent import ActivityAgent
from app.agents.quality_agent import QualityAgent
from app.agents.research_agent import ResearchAgent
from app.agents.schemas import (
    ActivityInput,
    QualityInput,
    QualityOutput,
    ResearchInput,
    ResearchOutput,
    VerifiedClaim,
    WriterInput,
    WriterOutput,
)
from app.agents.tools import ToolRegistry
from app.agents.writer_agent import WriterAgent
from app.ai.llm_service import LLMService
from app.workflows.state import EchoWorkflowState, WorkflowInput, WorkflowOutput


def _compute_weighted_confidence(q: QualityOutput) -> float:
    return round(
        0.30 * q.factual_score
        + 0.20 * q.relevance_score
        + 0.20 * q.voice_score
        + 0.15 * q.originality_score
        + 0.15 * q.clarity_score,
        2,
    )


def build_content_workflow(
    *,
    llm: LLMService,
    tools: ToolRegistry | None = None,
    db: Session | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
):
    """Compile a bounded LangGraph StateGraph with parallel research/voice branches.

    The graph ends at `persist_for_approval` and NEVER invokes any X publishing adapter.
    """
    registry = tools or ToolRegistry()
    activity_agent = ActivityAgent(llm=llm, tools=registry)
    research_agent = ResearchAgent(llm=llm, tools=registry)
    writer_agent = WriterAgent(llm=llm, tools=registry)
    quality_agent = QualityAgent(llm=llm, tools=registry)

    def _job_uuid(state: EchoWorkflowState) -> uuid.UUID | None:
        return uuid.UUID(state["job_id"]) if state.get("job_id") else None

    def load_context(state: EchoWorkflowState) -> dict[str, Any]:
        return {
            "node_traces": ["load_context"],
            "iteration_count": 0,
        }

    def research_branch(state: EchoWorkflowState) -> dict[str, Any]:
        try:
            out = research_agent.run_and_record(
                payload=ResearchInput(
                    topic=state["topic"],
                    source_excerpts=state.get("source_excerpts", []),
                ),
                workflow_node="research_branch",
                db=db,
                job_id=_job_uuid(state),
            )
            assert isinstance(out, ResearchOutput)
            return {
                "research_summary": out.summary,
                "verified_claims": [c.model_dump() for c in out.claims],
                "branch_notes": [f"research:{len(out.claims)}_claims"],
                "node_traces": ["research_branch"],
            }
        except Exception as exc:
            return {
                "research_summary": "",
                "verified_claims": [],
                "errors": [f"research_branch: {exc}"],
                "node_traces": ["research_branch:error"],
            }

    def voice_memory_branch(state: EchoWorkflowState) -> dict[str, Any]:
        try:
            out = activity_agent.run_and_record(
                payload=ActivityInput(
                    account_handle=state["account_handle"],
                    recent_posts=state.get("prior_posts", []),
                ),
                workflow_node="voice_memory_branch",
                db=db,
                job_id=_job_uuid(state),
            )
            return {
                "voice_examples": state.get("prior_posts", [])[:5],
                "branch_notes": [f"voice:{len(out.tone_observations)}_obs"],
                "node_traces": ["voice_memory_branch"],
            }
        except Exception as exc:
            return {
                "voice_examples": [],
                "errors": [f"voice_memory_branch: {exc}"],
                "node_traces": ["voice_memory_branch:error"],
            }

    def write_draft(state: EchoWorkflowState) -> dict[str, Any]:
        claims = [VerifiedClaim(**c) for c in state.get("verified_claims", [])]
        try:
            out = writer_agent.run_and_record(
                payload=WriterInput(
                    topic=state["topic"],
                    research_summary=state.get("research_summary", ""),
                    verified_claims=claims,
                    voice_preferences=state.get("voice_preferences", []),
                    voice_examples=state.get("voice_examples", []),
                    revision_notes=state.get("revision_notes"),
                ),
                workflow_node="write_draft",
                db=db,
                job_id=_job_uuid(state),
            )
            assert isinstance(out, WriterOutput)
            return {
                "draft_title": out.title,
                "draft_content": out.content,
                "audience_context": out.audience_context,
                "iteration_count": state.get("iteration_count", 0) + 1,
                "node_traces": ["write_draft"],
            }
        except Exception as exc:
            return {
                "errors": [f"write_draft: {exc}"],
                "iteration_count": state.get("iteration_count", 0) + 1,
                "final_status": "failed",
                "node_traces": ["write_draft:error"],
            }

    def evaluate_quality(state: EchoWorkflowState) -> dict[str, Any]:
        if state.get("final_status") == "failed" or not state.get("draft_content"):
            return {
                "hard_gate_passed": False,
                "final_status": "failed",
                "node_traces": ["evaluate_quality:skipped"],
            }
        claims = [VerifiedClaim(**c) for c in state.get("verified_claims", [])]
        try:
            out = quality_agent.run_and_record(
                payload=QualityInput(
                    draft_content=state["draft_content"],
                    verified_claims=claims,
                    prior_posts=state.get("prior_posts", []),
                    max_characters=state.get("max_characters", 280),
                ),
                workflow_node="evaluate_quality",
                db=db,
                job_id=_job_uuid(state),
            )
            assert isinstance(out, QualityOutput)
            score = _compute_weighted_confidence(out)
            return {
                "confidence_score": score,
                "hard_gate_passed": out.hard_gate_passed,
                "hard_gate_reasons": out.hard_gate_reasons,
                "revision_notes": out.revision_notes,
                "node_traces": ["evaluate_quality"],
            }
        except Exception as exc:
            return {
                "hard_gate_passed": False,
                "errors": [f"evaluate_quality: {exc}"],
                "final_status": "failed",
                "node_traces": ["evaluate_quality:error"],
            }

    def route_after_quality(state: EchoWorkflowState) -> str:
        if state.get("final_status") == "failed":
            return "persist_for_approval"
        if state.get("hard_gate_passed"):
            return "persist_for_approval"
        if state.get("iteration_count", 0) < state.get("max_iterations", 1):
            return "write_draft"
        return "persist_for_approval"

    def persist_for_approval(state: EchoWorkflowState) -> dict[str, Any]:
        if state.get("final_status") == "failed":
            status = "failed"
        elif state.get("hard_gate_passed"):
            status = "awaiting_approval"
        else:
            status = "blocked"
        return {
            "final_status": status,
            "node_traces": ["persist_for_approval"],
        }

    graph = StateGraph(EchoWorkflowState)
    graph.add_node("load_context", load_context)
    graph.add_node("research_branch", research_branch)
    graph.add_node("voice_memory_branch", voice_memory_branch)
    graph.add_node("write_draft", write_draft)
    graph.add_node("evaluate_quality", evaluate_quality)
    graph.add_node("persist_for_approval", persist_for_approval)

    # Bounded topology with parallel research + voice memory fan-out
    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "research_branch")
    graph.add_edge("load_context", "voice_memory_branch")
    graph.add_edge(["research_branch", "voice_memory_branch"], "write_draft")
    graph.add_edge("write_draft", "evaluate_quality")
    graph.add_conditional_edges(
        "evaluate_quality",
        route_after_quality,
        {
            "write_draft": "write_draft",
            "persist_for_approval": "persist_for_approval",
        },
    )
    graph.add_edge("persist_for_approval", END)

    return graph.compile(checkpointer=checkpointer or MemorySaver())


def run_content_workflow(
    *,
    workflow_input: WorkflowInput,
    llm: LLMService,
    tools: ToolRegistry | None = None,
    db: Session | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    thread_id: str | None = None,
) -> WorkflowOutput:
    compiled = build_content_workflow(
        llm=llm,
        tools=tools,
        db=db,
        checkpointer=checkpointer,
    )
    initial_state: EchoWorkflowState = {
        "user_id": str(workflow_input.user_id),
        "job_id": str(workflow_input.job_id) if workflow_input.job_id else None,
        "topic": workflow_input.topic,
        "account_handle": workflow_input.account_handle,
        "source_excerpts": workflow_input.source_excerpts,
        "voice_preferences": workflow_input.voice_preferences,
        "prior_posts": workflow_input.prior_posts,
        "max_iterations": workflow_input.max_iterations,
        "max_characters": workflow_input.max_characters,
        "branch_notes": [],
        "node_traces": [],
        "errors": [],
        "research_summary": "",
        "verified_claims": [],
        "voice_examples": [],
        "draft_title": "",
        "draft_content": "",
        "audience_context": "",
        "confidence_score": 0.0,
        "hard_gate_passed": False,
        "hard_gate_reasons": [],
        "revision_notes": None,
        "iteration_count": 0,
        "final_status": "",
    }
    config = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}
    final_state = compiled.invoke(initial_state, config=config)
    return WorkflowOutput(
        status=final_state.get("final_status", "failed"),
        draft_title=final_state.get("draft_title") or None,
        draft_content=final_state.get("draft_content") or None,
        confidence_score=float(final_state.get("confidence_score", 0.0)),
        hard_gate_passed=bool(final_state.get("hard_gate_passed", False)),
        hard_gate_reasons=list(final_state.get("hard_gate_reasons", [])),
        iterations_run=int(final_state.get("iteration_count", 0)),
        node_traces=list(final_state.get("node_traces", [])),
        errors=list(final_state.get("errors", [])),
    )
