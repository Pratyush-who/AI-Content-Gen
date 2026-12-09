"""Typed LangGraph state and input/output schemas for bounded Echo workflows."""

from __future__ import annotations

import operator
import uuid
from typing import Annotated, Any, TypedDict

from pydantic import BaseModel, Field


class WorkflowInput(BaseModel):
    user_id: uuid.UUID
    job_id: uuid.UUID | None = None
    topic: str = Field(..., min_length=1, max_length=255)
    account_handle: str = "@echo_creator"
    source_excerpts: list[dict[str, str]] = Field(default_factory=list)
    voice_preferences: list[str] = Field(default_factory=list)
    prior_posts: list[str] = Field(default_factory=list)
    max_iterations: int = Field(default=2, ge=1, le=5)
    max_characters: int = Field(default=280, ge=50, le=25000)


class WorkflowOutput(BaseModel):
    status: str  # "awaiting_approval" | "blocked" | "failed"
    draft_title: str | None = None
    draft_content: str | None = None
    confidence_score: float = 0.0
    hard_gate_passed: bool = False
    hard_gate_reasons: list[str] = Field(default_factory=list)
    iterations_run: int = 0
    node_traces: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class EchoWorkflowState(TypedDict):
    user_id: str
    job_id: str | None
    topic: str
    account_handle: str
    source_excerpts: list[dict[str, str]]
    voice_preferences: list[str]
    prior_posts: list[str]
    max_iterations: int
    max_characters: int

    # Parallel fan-out / fan-in reducers
    branch_notes: Annotated[list[str], operator.add]
    node_traces: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]

    # Workflow artifacts
    research_summary: str
    verified_claims: list[dict[str, Any]]
    voice_examples: list[str]
    draft_title: str
    draft_content: str
    audience_context: str
    confidence_score: float
    hard_gate_passed: bool
    hard_gate_reasons: list[str]
    revision_notes: str | None
    iteration_count: int
    final_status: str
