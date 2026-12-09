"""X archive, X post import, and external source ingestion endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies import get_ingestion_service, get_x_integration_service
from app.core.database import get_db
from app.core.errors import EchoError
from app.schemas.integrations import (
    SourceIngestRequest,
    SourceIngestResponse,
    XImportResponse,
)
from app.services.ingestion_service import SourceIngestionService
from app.services.x_import_service import XImportService, parse_x_archive_bytes
from app.services.x_integration_service import XIntegrationService

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/x-archive", response_model=XImportResponse)
async def import_x_archive(
    user_id: uuid.UUID = Query(...),
    author_handle: str = Query(default="@archive_owner"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> XImportResponse:
    raw = await file.read()
    posts = parse_x_archive_bytes(raw, author_handle=author_handle)
    summary = XImportService(db).import_posts(user_id=user_id, posts=posts)
    return XImportResponse(
        imported_count=summary.imported_count,
        skipped_duplicates=summary.skipped_duplicates,
        source=summary.source,
        is_mock=summary.is_mock,
    )


@router.post("/x-posts", response_model=XImportResponse)
def import_x_posts(
    user_id: uuid.UUID = Query(...),
    max_results: int = Query(default=25, ge=5, le=100),
    integration_service: XIntegrationService = Depends(get_x_integration_service),
    db: Session = Depends(get_db),
) -> XImportResponse:
    account, access_token = integration_service.get_valid_access_token(user_id)
    if not account.external_account_id:
        raise EchoError(
            code="X_ACCOUNT_ID_MISSING",
            message="Connected X account is missing external_account_id.",
            status_code=400,
        )
    summary = XImportService(db).import_from_x_client(
        user_id=user_id,
        x_client=integration_service.x_client,
        access_token=access_token,
        external_user_id=account.external_account_id,
        max_results=max_results,
    )
    return XImportResponse(
        imported_count=summary.imported_count,
        skipped_duplicates=summary.skipped_duplicates,
        source=summary.source,
        is_mock=summary.is_mock,
    )


@router.post("/sources", response_model=SourceIngestResponse)
def ingest_source(
    body: SourceIngestRequest,
    service: SourceIngestionService = Depends(get_ingestion_service),
) -> SourceIngestResponse:
    if body.kind in {"url", "github", "announcement"}:
        if not body.url:
            raise EchoError(
                code="SOURCE_URL_REQUIRED",
                message="A URL is required for this source kind.",
                status_code=400,
            )
        result = service.ingest_url(
            user_id=body.user_id,
            url=body.url,
            source_type=body.kind,
            permissions_notes=body.permissions_notes,
        )
    elif body.kind == "rss":
        if not body.url:
            raise EchoError(
                code="FEED_URL_REQUIRED",
                message="A feed URL is required for RSS ingestion.",
                status_code=400,
            )
        result = service.ingest_rss_feed(
            user_id=body.user_id,
            feed_url=body.url,
            permissions_notes=body.permissions_notes,
        )
    else:
        if not body.content:
            raise EchoError(
                code="SOURCE_CONTENT_REQUIRED",
                message="Content is required for text ingestion.",
                status_code=400,
            )
        result = service.ingest_pasted_text(
            user_id=body.user_id,
            title=body.title or "User note",
            content=body.content,
            source_url=body.url,
            author_or_publisher=body.author_or_publisher,
            permissions_notes=body.permissions_notes,
        )

    return SourceIngestResponse(
        documents_created=result.documents_created,
        skipped_duplicates=result.skipped_duplicates,
        document_ids=result.document_ids,
    )
