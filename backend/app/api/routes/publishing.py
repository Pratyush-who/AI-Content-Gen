"""Human-approved publishing and operation polling endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_publishing_service
from app.schemas.publishing import (
    ApprovalResponse,
    ApproveAndPublishRequest,
    ApproveAndPublishResponse,
    PublishingOperationResponse,
)
from app.services.publishing_service import PublishingService

router = APIRouter(tags=["publishing"])


@router.post(
    "/drafts/{draft_id}/approve-and-publish",
    response_model=ApproveAndPublishResponse,
)
def approve_and_publish(
    draft_id: uuid.UUID,
    body: ApproveAndPublishRequest,
    service: PublishingService = Depends(get_publishing_service),
) -> ApproveAndPublishResponse:
    approval, op, _ = service.approve_and_create_operation(
        draft_id=draft_id,
        draft_version_id=body.draft_version_id,
        user_id=body.user_id,
    )
    executed_op = service.execute_operation(
        operation_id=op.id,
        user_id=body.user_id,
    )
    return ApproveAndPublishResponse(
        approval=ApprovalResponse.model_validate(approval),
        operation=PublishingOperationResponse.model_validate(executed_op),
    )


@router.get("/publishing-operations", response_model=list[PublishingOperationResponse])
def list_publishing_operations(
    limit: int = Query(default=50, ge=1, le=200),
    service: PublishingService = Depends(get_publishing_service),
) -> list[PublishingOperationResponse]:
    ops = service.list_operations(limit=limit)
    return [PublishingOperationResponse.model_validate(o) for o in ops]


@router.get(
    "/publishing-operations/{operation_id}",
    response_model=PublishingOperationResponse,
)
def get_publishing_operation(
    operation_id: uuid.UUID,
    service: PublishingService = Depends(get_publishing_service),
) -> PublishingOperationResponse:
    op = service.get_operation(operation_id)
    return PublishingOperationResponse.model_validate(op)


@router.post(
    "/publishing-operations/{operation_id}/reconcile",
    response_model=PublishingOperationResponse,
)
def reconcile_publishing_operation(
    operation_id: uuid.UUID,
    user_id: uuid.UUID = Query(...),
    service: PublishingService = Depends(get_publishing_service),
) -> PublishingOperationResponse:
    op = service.reconcile_unknown_outcome(
        operation_id=operation_id,
        user_id=user_id,
    )
    return PublishingOperationResponse.model_validate(op)
