"""Pydantic schemas for human-approved publishing and operation audit endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ApproveAndPublishRequest(BaseModel):
    draft_version_id: uuid.UUID
    user_id: uuid.UUID


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    draft_version_id: uuid.UUID
    approved_by_user_id: uuid.UUID
    approved_at: datetime
    approval_action: str


class PublishingOperationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    draft_version_id: uuid.UUID
    approval_id: uuid.UUID
    idempotency_key: str
    status: str
    attempt_count: int
    provider_post_id: str | None
    provider_response_json: dict[str, Any]
    is_mock: bool
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ApproveAndPublishResponse(BaseModel):
    approval: ApprovalResponse
    operation: PublishingOperationResponse
