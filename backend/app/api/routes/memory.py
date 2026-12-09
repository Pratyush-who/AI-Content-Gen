"""Structured memory CRUD and proposal review endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_memory_service
from app.schemas.knowledge import (
    MemoryCreateRequest,
    MemoryEntryResponse,
    MemoryUpdateRequest,
)
from app.services.memory_service import MemoryService

router = APIRouter(prefix="/memory", tags=["memory"])


@router.get("", response_model=list[MemoryEntryResponse])
def list_memory(
    user_id: uuid.UUID = Query(...),
    category: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    service: MemoryService = Depends(get_memory_service),
) -> list[MemoryEntryResponse]:
    entries = service.list_entries(
        user_id=user_id,
        category=category,
        review_status=review_status,
    )
    return [MemoryEntryResponse.model_validate(e) for e in entries]


@router.post("", response_model=MemoryEntryResponse, status_code=status.HTTP_201_CREATED)
def create_memory(
    body: MemoryCreateRequest,
    service: MemoryService = Depends(get_memory_service),
) -> MemoryEntryResponse:
    entry = service.create_entry(
        user_id=body.user_id,
        category=body.category,
        title=body.title,
        content=body.content,
        source=body.source,
        proposed=body.proposed,
    )
    return MemoryEntryResponse.model_validate(entry)


@router.patch("/{entry_id}", response_model=MemoryEntryResponse)
def update_memory(
    entry_id: uuid.UUID,
    body: MemoryUpdateRequest,
    service: MemoryService = Depends(get_memory_service),
) -> MemoryEntryResponse:
    entry = service.update_entry(
        entry_id,
        category=body.category,
        title=body.title,
        content=body.content,
    )
    return MemoryEntryResponse.model_validate(entry)


@router.post("/{entry_id}/approve", response_model=MemoryEntryResponse)
def approve_memory(
    entry_id: uuid.UUID,
    service: MemoryService = Depends(get_memory_service),
) -> MemoryEntryResponse:
    entry = service.approve_entry(entry_id)
    return MemoryEntryResponse.model_validate(entry)


@router.post("/{entry_id}/reject", response_model=MemoryEntryResponse)
def reject_memory(
    entry_id: uuid.UUID,
    service: MemoryService = Depends(get_memory_service),
) -> MemoryEntryResponse:
    entry = service.reject_entry(entry_id)
    return MemoryEntryResponse.model_validate(entry)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    entry_id: uuid.UUID,
    service: MemoryService = Depends(get_memory_service),
) -> None:
    service.delete_entry(entry_id)
