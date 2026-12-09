"""Document upload, embedding pipeline, and hybrid retrieval endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_document_pipeline, get_retrieval_service
from app.core.database import get_db
from app.core.errors import EchoError
from app.models.knowledge import Document
from app.schemas.knowledge import (
    DocumentResponse,
    DocumentUploadRequest,
    DocumentUploadResponse,
    RetrievalQueryRequest,
    RetrievalQueryResponse,
    RetrievedChunkResponse,
)
from app.services.rag_pipeline import DocumentPipelineService
from app.services.retrieval_service import HybridRetrievalService

router = APIRouter(tags=["knowledge"])


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(
    user_id: uuid.UUID = Query(...),
    source_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    stmt = (
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at.desc())
    )
    if source_type is not None:
        stmt = stmt.where(Document.source_type == source_type)
    docs = list(db.scalars(stmt).all())
    return [DocumentResponse.model_validate(d) for d in docs]


@router.post(
    "/documents/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document_json(
    body: DocumentUploadRequest,
    pipeline: DocumentPipelineService = Depends(get_document_pipeline),
) -> DocumentUploadResponse:
    result = pipeline.ingest_document(
        user_id=body.user_id,
        source_type=body.source_type,
        title=body.title,
        raw_content=body.content,
        source_url=body.source_url,
        author_or_publisher=body.author_or_publisher,
        permissions_notes=body.permissions_notes,
    )
    return DocumentUploadResponse(
        document_id=result.document_id,
        chunks_created=result.chunks_created,
        embeddings_created=result.embeddings_created,
        deduplicated=result.deduplicated,
    )


@router.post(
    "/documents/upload-file",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document_file(
    user_id: uuid.UUID = Form(...),
    source_type: str = Form(default="uploaded_documents"),
    title: str = Form(...),
    file: UploadFile = File(...),
    pipeline: DocumentPipelineService = Depends(get_document_pipeline),
) -> DocumentUploadResponse:
    raw_bytes = await file.read()
    try:
        raw_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EchoError(
            code="INVALID_DOCUMENT_ENCODING",
            message="Uploaded document must be UTF-8 text or markdown.",
            status_code=400,
        ) from exc

    result = pipeline.ingest_document(
        user_id=user_id,
        source_type=source_type,
        title=title,
        raw_content=raw_text,
    )
    return DocumentUploadResponse(
        document_id=result.document_id,
        chunks_created=result.chunks_created,
        embeddings_created=result.embeddings_created,
        deduplicated=result.deduplicated,
    )


@router.post("/retrieval/query", response_model=RetrievalQueryResponse)
def query_retrieval(
    body: RetrievalQueryRequest,
    retrieval: HybridRetrievalService = Depends(get_retrieval_service),
) -> RetrievalQueryResponse:
    results = retrieval.retrieve(
        user_id=body.user_id,
        query=body.query,
        top_k=body.top_k,
        source_types=body.source_types,
        exclude_source_types=body.exclude_source_types,
        use_reranker=body.use_reranker,
    )
    return RetrievalQueryResponse(
        query=body.query,
        count=len(results),
        items=[
            RetrievedChunkResponse(
                chunk_id=r.chunk_id,
                document_id=r.document_id,
                document_title=r.document_title,
                source_type=r.source_type,
                source_url=r.source_url,
                content=r.content,
                vector_score=r.vector_score,
                lexical_score=r.lexical_score,
                combined_score=r.combined_score,
                metadata=r.metadata,
            )
            for r in results
        ],
    )
