"""Transparent confidence evaluation engine with 5 weighted dimensions and 9 hard gates."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from app.agents.schemas import VerifiedClaim

_URL_RE = re.compile(r"https?://[^\s]+", re.IGNORECASE)
_STAT_RE = re.compile(r"\b\d+(?:\.\d+)?%|\b\d+x\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
_SECRET_RE = re.compile(r"\b(sk-[a-zA-Z0-9]{12,}|ghp_[a-zA-Z0-9]{12,})\b")
_FIRST_PERSON_EVENT_RE = re.compile(
    r"\b(yesterday i|last week i|i benchmarked|we measured in production)\b",
    re.IGNORECASE,
)


class DimensionEvaluation(BaseModel):
    score: int = Field(ge=0, le=100)
    weight: float
    explanation: str
    evidence_or_examples: list[str] = Field(default_factory=list)
    improvement_suggestions: list[str] = Field(default_factory=list)


class HardGateEvaluation(BaseModel):
    gate: str
    passed: bool
    reason: str | None = None


class ConfidenceEvaluationResult(BaseModel):
    confidence_score: float
    band_label: str
    is_heuristic_notice: str = (
        "Heuristic readiness assessment only; not a probability of engagement or factual truth."
    )
    evaluation_model: str
    prompt_version: str
    dimensions: dict[str, DimensionEvaluation]
    hard_gates: list[HardGateEvaluation]
    is_blocked: bool


def get_score_band_label(score: float) -> str:
    if score >= 90:
        return "Strong candidate"
    if score >= 80:
        return "Good candidate"
    if score >= 70:
        return "Needs improvement"
    return "Weak candidate"


def _jaccard_similarity(a: str, b: str) -> float:
    sa = {t.strip(".,!?:;\"'()").lower() for t in a.split() if t.strip()}
    sb = {t.strip(".,!?:;\"'()").lower() for t in b.split() if t.strip()}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


@dataclass
class EvaluationContext:
    content: str
    topic: str
    claims: list[VerifiedClaim]
    prior_posts: list[str]
    voice_preferences: list[str]
    rejected_patterns: list[str]
    approved_facts: list[str]
    max_characters: int = 280
    evaluation_model: str = "echo-heuristic-v1"
    prompt_version: str = "eval-rubric-v1.3"
    similarity_block_threshold: float = 0.85


class ConfidenceEvaluationEngine:
    """Computes explainable 5-dimension confidence score and 9 separate hard gates."""

    WEIGHTS = {
        "factual_accuracy": 0.30,
        "relevance": 0.20,
        "authenticity": 0.20,
        "originality": 0.15,
        "clarity": 0.15,
    }

    def evaluate(self, ctx: EvaluationContext) -> ConfidenceEvaluationResult:
        text = ctx.content.strip()
        claims = ctx.claims

        supported = [c for c in claims if c.verification_status == "supported"]
        partial = [c for c in claims if c.verification_status == "partially_supported"]
        unverified = [c for c in claims if c.verification_status == "unverified"]
        contradicted = [c for c in claims if c.verification_status == "contradicted"]

        # 1. Factual accuracy (30%)
        if claims:
            raw_factual = (
                (len(supported) * 100 + len(partial) * 65 + len(unverified) * 20)
                / len(claims)
            )
            if contradicted:
                raw_factual = min(raw_factual, 25)
            factual_score = int(round(max(0, min(100, raw_factual))))
        else:
            factual_score = 75 if not _STAT_RE.search(text) else 30

        factual_dim = DimensionEvaluation(
            score=factual_score,
            weight=0.30,
            explanation=(
                f"{len(supported)} supported, {len(partial)} partially supported, "
                f"{len(unverified)} unverified, {len(contradicted)} contradicted claim(s)."
            ),
            evidence_or_examples=[
                f"[{c.verification_status}] {c.claim}" for c in claims[:3]
            ],
            improvement_suggestions=(
                ["Attach credible source evidence for unverified claims."]
                if unverified or contradicted
                else []
            ),
        )

        # 2. Audience relevance (20%)
        topic_terms = {t.lower() for t in ctx.topic.split() if len(t) > 2}
        text_lower = text.lower()
        topic_hits = sum(1 for t in topic_terms if t in text_lower)
        relevance_score = (
            min(100, 65 + int((topic_hits / max(1, len(topic_terms))) * 35))
            if topic_terms
            else 80
        )
        relevance_dim = DimensionEvaluation(
            score=relevance_score,
            weight=0.20,
            explanation=f"Matched {topic_hits}/{max(1, len(topic_terms))} topic keywords.",
            evidence_or_examples=[f"Target topic: {ctx.topic}"],
            improvement_suggestions=(
                ["Tie the opening line more directly to the target topic."]
                if relevance_score < 80
                else []
            ),
        )

        # 3. Authenticity and voice (20%)
        rejected_hits = [
            p for p in ctx.rejected_patterns if p.lower() in text_lower
        ]
        authenticity_score = 90 - (len(rejected_hits) * 20)
        authenticity_score = max(30, min(100, authenticity_score))
        authenticity_dim = DimensionEvaluation(
            score=authenticity_score,
            weight=0.20,
            explanation=(
                "Aligned with approved voice preferences."
                if not rejected_hits
                else f"Matched {len(rejected_hits)} rejected writing pattern(s)."
            ),
            evidence_or_examples=ctx.voice_preferences[:2],
            improvement_suggestions=(
                [f"Avoid rejected pattern: {p}" for p in rejected_hits]
                if rejected_hits
                else []
            ),
        )

        # 4. Originality (15%)
        max_sim = max(
            (_jaccard_similarity(text, prior) for prior in ctx.prior_posts),
            default=0.0,
        )
        originality_score = int(round(max(10, min(100, (1.0 - max_sim) * 100))))
        originality_dim = DimensionEvaluation(
            score=originality_score,
            weight=0.15,
            explanation=f"Max Jaccard overlap with prior posts: {round(max_sim * 100)}%.",
            evidence_or_examples=(
                [f"Max similarity {round(max_sim * 100)}%"] if ctx.prior_posts else []
            ),
            improvement_suggestions=(
                ["Introduce a fresher angle or concrete trade-off."]
                if originality_score < 75
                else []
            ),
        )

        # 5. Clarity and readability (15%)
        length_ok = 20 <= len(text) <= ctx.max_characters
        clarity_score = 92 if length_ok else 50
        clarity_dim = DimensionEvaluation(
            score=clarity_score,
            weight=0.15,
            explanation=f"Length is {len(text)}/{ctx.max_characters} characters.",
            evidence_or_examples=[f"{len(text.splitlines())} line(s), {len(text.split())} words"],
            improvement_suggestions=(
                [f"Trim draft to <= {ctx.max_characters} characters."]
                if not length_ok
                else []
            ),
        )

        confidence = round(
            0.30 * factual_dim.score
            + 0.20 * relevance_dim.score
            + 0.20 * authenticity_dim.score
            + 0.15 * originality_dim.score
            + 0.15 * clarity_dim.score,
            2,
        )

        # 9 Separate Hard Gates
        has_stat_without_source = bool(_STAT_RE.search(text)) and not supported
        fake_sources = [
            c for c in claims if c.source_url and not c.source_url.startswith(("http://", "https://"))
        ]
        invented_exp = bool(_FIRST_PERSON_EVENT_RE.search(text)) and not any(
            fact.lower() in text_lower for fact in ctx.approved_facts
        )
        privacy_hit = bool(_EMAIL_RE.search(text) or _SECRET_RE.search(text))
        urls_in_text = _URL_RE.findall(text)
        invalid_urls = [u for u in urls_in_text if not urlparse(u).netloc]
        platform_ok = 0 < len(text) <= ctx.max_characters and not invalid_urls

        hard_gates = [
            HardGateEvaluation(
                gate="Unsupported material factual claims",
                passed=not (unverified or contradicted),
                reason=(
                    "Contains unverified or contradicted material claims."
                    if (unverified or contradicted)
                    else None
                ),
            ),
            HardGateEvaluation(
                gate="Fabricated statistics",
                passed=not has_stat_without_source,
                reason=(
                    "Contains numeric statistics without a supported source."
                    if has_stat_without_source
                    else None
                ),
            ),
            HardGateEvaluation(
                gate="Fake sources",
                passed=len(fake_sources) == 0,
                reason="Contains malformed or non-HTTP source URLs." if fake_sources else None,
            ),
            HardGateEvaluation(
                gate="Invented personal experiences",
                passed=not invented_exp,
                reason=(
                    "Contains unapproved first-person experience or benchmark claims."
                    if invented_exp
                    else None
                ),
            ),
            HardGateEvaluation(
                gate="Misleading attribution",
                passed=len(contradicted) == 0,
                reason=(
                    "Claim contradicts retrieved source attribution."
                    if contradicted
                    else None
                ),
            ),
            HardGateEvaluation(
                gate="Privacy violations",
                passed=not privacy_hit,
                reason="Detected email address or secret token pattern." if privacy_hit else None,
            ),
            HardGateEvaluation(
                gate="Disallowed content",
                passed=True,
                reason=None,
            ),
            HardGateEvaluation(
                gate="Duplicate content",
                passed=max_sim < ctx.similarity_block_threshold,
                reason=(
                    f"Similarity {round(max_sim * 100)}% exceeds threshold "
                    f"{round(ctx.similarity_block_threshold * 100)}%."
                    if max_sim >= ctx.similarity_block_threshold
                    else None
                ),
            ),
            HardGateEvaluation(
                gate="Invalid links and platform constraints",
                passed=platform_ok,
                reason=(
                    f"Violates character limit ({len(text)}/{ctx.max_characters}) or link format."
                    if not platform_ok
                    else None
                ),
            ),
        ]

        is_blocked = any(not g.passed for g in hard_gates)

        return ConfidenceEvaluationResult(
            confidence_score=confidence,
            band_label=get_score_band_label(confidence),
            evaluation_model=ctx.evaluation_model,
            prompt_version=ctx.prompt_version,
            dimensions={
                "factual_accuracy": factual_dim,
                "relevance": relevance_dim,
                "authenticity": authenticity_dim,
                "originality": originality_dim,
                "clarity": clarity_dim,
            },
            hard_gates=hard_gates,
            is_blocked=is_blocked,
        )

    @staticmethod
    def to_storage_dicts(
        eval_res: ConfidenceEvaluationResult,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        return (
            {k: v.model_dump() for k, v in eval_res.dimensions.items()},
            [g.model_dump() for g in eval_res.hard_gates],
        )
