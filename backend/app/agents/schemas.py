"""Structured Pydantic input and output schemas for all 7 Echo agents."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ActivityInput(BaseModel):
    account_handle: str
    recent_posts: list[str] = Field(default_factory=list)


class ActivityOutput(BaseModel):
    posting_cadence_summary: str
    dominant_topics: list[str]
    tone_observations: list[str]


class TrendInput(BaseModel):
    focus_domains: list[str] = Field(default_factory=list)
    feed_snippets: list[str] = Field(default_factory=list)


class TrendCandidate(BaseModel):
    topic: str
    category: str
    relevance_score: int = Field(ge=0, le=100)
    rationale: str


class TrendOutput(BaseModel):
    trends: list[TrendCandidate]


class ResearchInput(BaseModel):
    topic: str
    source_excerpts: list[dict[str, str]] = Field(default_factory=list)


class VerifiedClaim(BaseModel):
    claim: str
    verification_status: str = Field(
        pattern="^(supported|partially_supported|contradicted|unverified)$"
    )
    source_url: str | None = None
    source_title: str | None = None
    evidence_note: str


class ResearchOutput(BaseModel):
    summary: str
    claims: list[VerifiedClaim]


class WriterInput(BaseModel):
    topic: str
    research_summary: str
    verified_claims: list[VerifiedClaim] = Field(default_factory=list)
    voice_preferences: list[str] = Field(default_factory=list)
    voice_examples: list[str] = Field(default_factory=list)
    revision_notes: str | None = None


class WriterOutput(BaseModel):
    title: str
    content: str
    audience_context: str
    used_claims: list[str] = Field(default_factory=list)


class AnalyticsInput(BaseModel):
    snapshots: list[dict[str, object]] = Field(default_factory=list)


class AnalyticsOutput(BaseModel):
    summary: str
    best_post_type: str | None = None
    recommendations: list[str]


class MemoryInput(BaseModel):
    recent_posts: list[str] = Field(default_factory=list)
    existing_memory_titles: list[str] = Field(default_factory=list)


class CandidateMemory(BaseModel):
    category: str = Field(
        pattern="^(writing_preference|approved_fact|project_interest)$"
    )
    title: str
    content: str


class MemoryOutput(BaseModel):
    candidates: list[CandidateMemory]


class QualityInput(BaseModel):
    draft_content: str
    verified_claims: list[VerifiedClaim] = Field(default_factory=list)
    prior_posts: list[str] = Field(default_factory=list)
    max_characters: int = 280


class QualityOutput(BaseModel):
    factual_score: int = Field(ge=0, le=100)
    relevance_score: int = Field(ge=0, le=100)
    voice_score: int = Field(ge=0, le=100)
    originality_score: int = Field(ge=0, le=100)
    clarity_score: int = Field(ge=0, le=100)
    unsupported_claims: list[str] = Field(default_factory=list)
    hard_gate_passed: bool
    hard_gate_reasons: list[str] = Field(default_factory=list)
    revision_notes: str | None = None
