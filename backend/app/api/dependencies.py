"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import TokenCipher
from app.integrations.x.mock_client import MockXClient
from app.integrations.x.oauth import MockXOAuthClient, XOAuthClient
from app.integrations.x.official_client import OfficialXClient
from app.services.ingestion_service import SourceIngestionService
from app.services.job_service import JobService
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
