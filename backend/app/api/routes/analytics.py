"""Analytics overview and snapshot refresh endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.dependencies import get_analytics_service
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


class SnapshotCaptureRequest(BaseModel):
    post_id: uuid.UUID
    provider_post_id: str
    metrics: dict[str, int | None]


@router.get("/overview")
def get_analytics_overview(
    user_id: uuid.UUID = Query(...),
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict[str, Any]:
    return service.get_overview(user_id=user_id)


@router.post("/snapshots")
def capture_analytics_snapshot(
    body: SnapshotCaptureRequest,
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict[str, Any]:
    snap = service.capture_snapshot(
        post_id=body.post_id,
        provider_post_id=body.provider_post_id,
        metrics=body.metrics,
    )
    return {
        "id": str(snap.id),
        "post_id": str(snap.post_id),
        "captured_at": snap.captured_at.isoformat(),
        "metrics_json": snap.metrics_json,
        "availability_json": snap.availability_json,
    }
