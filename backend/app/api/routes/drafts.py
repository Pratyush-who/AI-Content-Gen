"""Content Studio draft generation, versioning, and review queue API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_content_studio_service
from app.schemas.drafts import (
    DraftEditRequest,
    DraftGenerateRequest,
    DraftResponse,
    DraftVersionResponse,
)
from app.services.content_studio_service import ContentStudioService

router = APIRouter(prefix="/drafts", tags=["drafts"])


@router.post("/generate", response_model=DraftResponse, status_code=status.HTTP_201_CREATED)
def generate_draft(
    body: DraftGenerateRequest,
    service: ContentStudioService = Depends(get_content_studio_service),
) -> DraftResponse:
    draft = service.generate_draft(
        user_id=body.user_id,
        topic=body.topic,
        post_type=body.post_type,
        num_candidates=body.num_candidates,
        max_characters=body.max_characters,
    )
    return DraftResponse.model_validate(draft)


@router.get("", response_model=list[DraftResponse])
def list_drafts(
    user_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    service: ContentStudioService = Depends(get_content_studio_service),
) -> list[DraftResponse]:
    drafts = service.list_drafts(user_id=user_id, status=status_filter)
    return [DraftResponse.model_validate(d) for d in drafts]


@router.get("/{draft_id}", response_model=DraftResponse)
def get_draft(
    draft_id: uuid.UUID,
    service: ContentStudioService = Depends(get_content_studio_service),
) -> DraftResponse:
    draft = service.get_draft(draft_id)
    return DraftResponse.model_validate(draft)


@router.get("/{draft_id}/versions", response_model=list[DraftVersionResponse])
def list_draft_versions(
    draft_id: uuid.UUID,
    service: ContentStudioService = Depends(get_content_studio_service),
) -> list[DraftVersionResponse]:
    draft = service.get_draft(draft_id)
    return [DraftVersionResponse.model_validate(v) for v in draft.versions]


@router.post("/{draft_id}/edit", response_model=DraftResponse)
def edit_draft(
    draft_id: uuid.UUID,
    body: DraftEditRequest,
    service: ContentStudioService = Depends(get_content_studio_service),
) -> DraftResponse:
    draft = service.edit_draft(
        draft_id=draft_id,
        content=body.content,
        max_characters=body.max_characters,
    )
    return DraftResponse.model_validate(draft)


@router.post("/{draft_id}/regenerate", response_model=DraftResponse)
def regenerate_draft(
    draft_id: uuid.UUID,
    service: ContentStudioService = Depends(get_content_studio_service),
) -> DraftResponse:
    draft = service.regenerate_draft(draft_id=draft_id)
    return DraftResponse.model_validate(draft)
