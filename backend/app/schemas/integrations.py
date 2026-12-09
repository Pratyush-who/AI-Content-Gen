"""Pydantic schemas for X integration and source ingestion endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class XStatusResponse(BaseModel):
    connected: bool
    handle: str | None
    status: str
    scopes: list[str]
    is_mock: bool
    token_expires_at: datetime | None


class XOAuthStartResponse(BaseModel):
    authorization_url: str
    state: str
    is_mock: bool


class XOAuthCallbackRequest(BaseModel):
    code: str = Field(..., min_length=1)
    state: str = Field(..., min_length=1)


class XImportResponse(BaseModel):
    imported_count: int
    skipped_duplicates: int
    source: str
    is_mock: bool


class SourceIngestRequest(BaseModel):
    user_id: uuid.UUID
    kind: str = Field(..., pattern="^(url|rss|text|github|announcement)$")
    url: str | None = None
    title: str | None = None
    content: str | None = None
    author_or_publisher: str | None = None
    permissions_notes: str = "User-submitted permitted source"


class SourceIngestResponse(BaseModel):
    documents_created: int
    skipped_duplicates: int
    document_ids: list[uuid.UUID]
