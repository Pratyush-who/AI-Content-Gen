"""Pydantic schemas for Content Studio and Draft versioning APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DraftGenerateRequest(BaseModel):
    user_id: uuid.UUID
    topic: str = Field(..., min_length=1, max_length=255)
    post_type: str = "insight"
    num_candidates: int = Field(default=2, ge=1, le=4)
    max_characters: int = Field(default=280, ge=50, le=25000)


class DraftEditRequest(BaseModel):
    content: str = Field(..., min_length=1)
    max_characters: int = Field(default=280, ge=50, le=25000)


class DraftEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim: str
    source_url: str | None
    source_title: str | None
    publisher_domain: str | None
    retrieved_at: datetime
    verification_status: str
    evidence_note: str


class DraftVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    draft_id: uuid.UUID
    version_number: int
    content: str
    character_count: int
    confidence_score: float
    score_breakdown_json: dict[str, Any]
    hard_gate_results_json: list[dict[str, Any]]
    evaluation_version: str
    is_blocked: bool
    metadata_json: dict[str, Any]
    evidence: list[DraftEvidenceResponse] = Field(default_factory=list)
    created_at: datetime


class DraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    topic: str
    post_type: str
    status: str
    current_version_id: uuid.UUID | None
    versions: list[DraftVersionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
