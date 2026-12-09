"""Trend discovery and research task endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import get_trend_research_service
from app.services.trend_service import TrendAndResearchService

router = APIRouter(tags=["trends_and_research"])


class ResearchCreateRequest(BaseModel):
    user_id: uuid.UUID
    query: str = Field(..., min_length=1, max_length=512)


class ResearchSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_type: str
    source_url: str
    title: str
    publisher_domain: str | None
    retrieved_at: datetime
    reliability: str


class ResearchTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    query: str
    status: str
    summary: str | None
    saved_to_knowledge_base: bool
    claims_json: list[dict[str, Any]]
    sources: list[ResearchSourceResponse] = Field(default_factory=list)
    created_at: datetime


@router.get("/trends")
def get_trends(
    user_id: uuid.UUID = Query(...),
    service: TrendAndResearchService = Depends(get_trend_research_service),
) -> list[dict[str, Any]]:
    return service.discover_trends(user_id=user_id)


@router.post("/trends/discover")
def discover_trends(
    user_id: uuid.UUID = Query(...),
    service: TrendAndResearchService = Depends(get_trend_research_service),
) -> list[dict[str, Any]]:
    return service.discover_trends(user_id=user_id)


@router.get("/research", response_model=list[ResearchTaskResponse])
def list_research(
    user_id: uuid.UUID = Query(...),
    service: TrendAndResearchService = Depends(get_trend_research_service),
) -> list[ResearchTaskResponse]:
    tasks = service.list_research_tasks(user_id=user_id)
    return [ResearchTaskResponse.model_validate(t) for t in tasks]


@router.post("/research", response_model=ResearchTaskResponse)
def run_research(
    body: ResearchCreateRequest,
    service: TrendAndResearchService = Depends(get_trend_research_service),
) -> ResearchTaskResponse:
    task = service.run_research(user_id=body.user_id, query=body.query)
    return ResearchTaskResponse.model_validate(task)


@router.post("/research/{task_id}/save", response_model=ResearchTaskResponse)
def toggle_save_research(
    task_id: uuid.UUID,
    service: TrendAndResearchService = Depends(get_trend_research_service),
) -> ResearchTaskResponse:
    task = service.toggle_save_research(task_id=task_id)
    return ResearchTaskResponse.model_validate(task)
