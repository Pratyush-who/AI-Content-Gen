"""Factory helpers for provider-independent LLM and embedding services."""

from __future__ import annotations

from typing import Any

from app.ai.embeddings import (
    DeterministicLocalEmbeddingProvider,
    EmbeddingProvider,
    OpenAIEmbeddingProvider,
)
from app.ai.llm_service import (
    LLMConfig,
    LLMService,
    MockLLMProvider,
    OpenAICompatibleProvider,
)
from app.core.config import get_settings


def _dev_mock_responder(_sys: str, _user_prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    title = schema.get("title", "")
    if title == "ResearchOutput":
        return {
            "summary": (
                "Local development research summary (mock LLM). "
                "Configure OPENAI_API_KEY for live model synthesis."
            ),
            "claims": [
                {
                    "claim": "PostgreSQL + pgvector keeps transactional and vector state together.",
                    "verification_status": "supported",
                    "source_url": "https://github.com/pgvector/pgvector",
                    "source_title": "pgvector Documentation",
                    "evidence_note": "Verified in local mock evaluation.",
                }
            ],
        }
    if title == "WriterOutput":
        return {
            "title": "Local-first AI architecture",
            "content": (
                "Local-first AI workflows stay reliable when PostgreSQL, pgvector, "
                "and explicit human approval gates work together."
            ),
            "audience_context": "Software & AI engineers",
            "used_claims": ["PostgreSQL + pgvector keeps transactional and vector state together."],
        }
    return {}


def build_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    if settings.openai_api_key and settings.echo_llm_provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model=settings.echo_embedding_model,
        )
    return DeterministicLocalEmbeddingProvider()


def build_llm_service() -> LLMService:
    settings = get_settings()
    if settings.openai_api_key and settings.echo_llm_provider == "openai":
        return LLMService(
            provider=OpenAICompatibleProvider(),
            config=LLMConfig(
                provider="openai",
                model=settings.echo_llm_model,
                api_key=settings.openai_api_key,
            ),
        )
    return LLMService(
        provider=MockLLMProvider(_dev_mock_responder),
        config=LLMConfig(provider="mock", model="mock-echo-v1"),
    )
