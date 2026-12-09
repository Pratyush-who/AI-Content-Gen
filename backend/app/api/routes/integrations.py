"""X integration OAuth and status endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_x_integration_service
from app.schemas.integrations import (
    XOAuthCallbackRequest,
    XOAuthStartResponse,
    XStatusResponse,
)
from app.services.x_integration_service import XIntegrationService

router = APIRouter(prefix="/integrations/x", tags=["integrations"])


@router.get("/status", response_model=XStatusResponse)
def get_x_status(
    user_id: uuid.UUID = Query(...),
    service: XIntegrationService = Depends(get_x_integration_service),
) -> XStatusResponse:
    account = service.get_account(user_id)
    if account is None:
        return XStatusResponse(
            connected=False,
            handle=None,
            status="disconnected",
            scopes=[],
            is_mock=service.x_client.is_mock,
            token_expires_at=None,
        )
    return XStatusResponse(
        connected=account.status == "connected",
        handle=account.account_handle,
        status=account.status,
        scopes=list(account.scopes_json or []),
        is_mock=bool((account.metadata_json or {}).get("is_mock", service.x_client.is_mock)),
        token_expires_at=account.token_expires_at,
    )


@router.post("/connect", response_model=XOAuthStartResponse)
def start_x_connect(
    user_id: uuid.UUID = Query(...),
    service: XIntegrationService = Depends(get_x_integration_service),
) -> XOAuthStartResponse:
    challenge = service.start_connect(user_id=user_id)
    return XOAuthStartResponse(
        authorization_url=challenge.authorization_url,
        state=challenge.state,
        is_mock=service.x_client.is_mock,
    )


@router.post("/callback", response_model=XStatusResponse)
def complete_x_callback(
    body: XOAuthCallbackRequest,
    user_id: uuid.UUID = Query(...),
    service: XIntegrationService = Depends(get_x_integration_service),
) -> XStatusResponse:
    account = service.complete_callback(
        user_id=user_id,
        code=body.code,
        state=body.state,
    )
    return XStatusResponse(
        connected=account.status == "connected",
        handle=account.account_handle,
        status=account.status,
        scopes=list(account.scopes_json or []),
        is_mock=bool((account.metadata_json or {}).get("is_mock", False)),
        token_expires_at=account.token_expires_at,
    )


@router.post("/disconnect", response_model=XStatusResponse)
def disconnect_x(
    user_id: uuid.UUID = Query(...),
    service: XIntegrationService = Depends(get_x_integration_service),
) -> XStatusResponse:
    account = service.disconnect(user_id=user_id)
    return XStatusResponse(
        connected=False,
        handle=account.account_handle,
        status=account.status,
        scopes=[],
        is_mock=service.x_client.is_mock,
        token_expires_at=None,
    )
