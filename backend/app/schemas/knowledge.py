"""Pydantic schemas for Memory CRUD, Document Upload, and Hybrid Retrieval APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MemoryCreateRequest(BaseModel):
    user_id: uuid.UUID
    category: str
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    source: str = "user"
    proposed: bool = False


class MemoryUpdateRequest(BaseModel):
    category: str | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, min_length=1)


class MemoryEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    category: str
    title: str
    content: str
    source: str
    is_active: bool
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class DocumentUploadRequest(BaseModel):
    user_id: uuid.UUID
    source_type: str = "uploaded_documents"
    title: str = Field(..., min_length=1, max_length=512)
    content: str = Field(..., min_length=1)
    source_url: str | None = None
    author_or_publisher: str | None = None
    permissions_notes: str | None = None


class DocumentUploadResponse(BaseModel):
    document_id: uuid.UUID
    chunks_created: int
    embeddings_created: int
    deduplicated: bool


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    source_type: str
    source_url: str | None
    title: str
    author_or_publisher: str | None
    metadata_json: dict[str, Any]
    created_at: datetime


class RetrievalQueryRequest(BaseModel):
    user_id: uuid.UUID
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=25)
    source_types: list[str] | None = None
    exclude_source_types: list[str] | None = None
    use_reranker: bool = True


class RetrievedChunkResponse(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    source_type: str
    source_url: str | None
    content: str
    vector_score: float
    lexical_score: float
    combined_score: float
    metadata: dict[str, Any]


class RetrievalQueryResponse(BaseModel):
    query: str
    count: int
    items: list[RetrievedChunkResponse]
