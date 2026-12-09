"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from app.ai.embeddings import EmbeddingProvider
from app.ai.factory import build_embedding_provider, build_llm_service
from app.ai.llm_service import LLMService
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import TokenCipher
from app.integrations.x.mock_client import MockXClient
from app.integrations.x.oauth import MockXOAuthClient, XOAuthClient
from app.integrations.x.official_client import OfficialXClient
from app.services.analytics_service import AnalyticsService
from app.services.content_studio_service import ContentStudioService
from app.services.ingestion_service import SourceIngestionService
from app.services.job_service import JobService
from app.services.memory_service import MemoryService
from app.services.publishing_service import PublishingService
from app.services.rag_pipeline import DocumentPipelineService
from app.services.retrieval_service import HybridRetrievalService
from app.services.trend_service import TrendAndResearchService
from app.services.x_integration_service import XIntegrationService


def get_job_service(db: Session = Depends(get_db)) -> JobService:
    return JobService(db=db)


def get_x_integration_service(db: Session = Depends(get_db)) -> XIntegrationService:
    settings = get_settings()
    key_material = settings.echo_token_encryption_key or "local-dev-ephemeral-key"
    cipher = TokenCipher(key_material)

    if settings.x_use_mock_publisher or not settings.x_client_id:
        return XIntegrationService(
            db=db,
            oauth_client=MockXOAuthClient(),
            x_client=MockXClient(),
            cipher=cipher,
        )

    return XIntegrationService(
        db=db,
        oauth_client=XOAuthClient(
            client_id=settings.x_client_id,
            client_secret=settings.x_client_secret,
            redirect_uri=settings.x_redirect_uri,
            api_base_url=settings.x_api_base_url,
            authorize_url=settings.x_authorize_url,
        ),
        x_client=OfficialXClient(api_base_url=settings.x_api_base_url),
        cipher=cipher,
    )


def get_ingestion_service(db: Session = Depends(get_db)) -> SourceIngestionService:
    return SourceIngestionService(db=db)


def get_embedding_provider() -> EmbeddingProvider:
    return build_embedding_provider()


def get_document_pipeline(
    db: Session = Depends(get_db),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
) -> DocumentPipelineService:
    return DocumentPipelineService(db=db, embedding_provider=embedding_provider)


def get_retrieval_service(
    db: Session = Depends(get_db),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
) -> HybridRetrievalService:
    return HybridRetrievalService(db=db, embedding_provider=embedding_provider)


def get_memory_service(db: Session = Depends(get_db)) -> MemoryService:
    return MemoryService(db=db)


def get_llm_service() -> LLMService:
    return build_llm_service()


def get_content_studio_service(
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
    retrieval: HybridRetrievalService = Depends(get_retrieval_service),
    memory: MemoryService = Depends(get_memory_service),
) -> ContentStudioService:
    return ContentStudioService(
        db=db,
        llm=llm,
        retrieval=retrieval,
        memory=memory,
    )


def get_publishing_service(
    db: Session = Depends(get_db),
    x_integration: XIntegrationService = Depends(get_x_integration_service),
) -> PublishingService:
    return PublishingService(
        db=db,
        x_integration=x_integration,
        x_client=x_integration.x_client,
    )


def get_analytics_service(db: Session = Depends(get_db)) -> AnalyticsService:
    return AnalyticsService(db=db)


def get_trend_research_service(
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
    retrieval: HybridRetrievalService = Depends(get_retrieval_service),
) -> TrendAndResearchService:
    return TrendAndResearchService(db=db, llm=llm, retrieval=retrieval)
