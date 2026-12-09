"""End-to-end RAG document pipeline: Parse -> Clean -> Chunk -> Metadata -> Embed -> Store."""

from __future__ import annotations

import hashlib
import html
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import EmbeddingProvider
from app.core.errors import EchoError
from app.models.knowledge import Document, DocumentChunk, Embedding

KNOWLEDGE_SOURCE_TYPES = frozenset(
    {
        "historical_posts",
        "uploaded_documents",
        "project_descriptions",
        "approved_personal_facts",
        "writing_examples",
        "research_documents",
        "published_content",
        # Ingestion aliases
        "x_archive",
        "x_api",
        "rss_feed",
        "web_page",
        "user_text",
    }
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class PipelineIngestResult:
    document_id: uuid.UUID
    chunks_created: int
    embeddings_created: int
    deduplicated: bool


def parse_and_clean(raw_content: str) -> str:
    """Strip HTML tags/control characters and normalize whitespace."""
    unescaped = html.unescape(raw_content)
    no_tags = _HTML_TAG_RE.sub(" ", unescaped)
    no_ctrl = _CTRL_RE.sub(" ", no_tags)
    return _WS_RE.sub(" ", no_ctrl).strip()


def chunk_with_overlap(
    text: str, *, chunk_words: int = 180, overlap_words: int = 30
) -> list[str]:
    """Split cleaned text into overlapping word chunks."""
    words = text.split()
    if not words:
        return []
    if len(words) <= chunk_words:
        return [" ".join(words)]

    chunks: list[str] = []
    step = max(1, chunk_words - overlap_words)
    for start in range(0, len(words), step):
        slice_words = words[start : start + chunk_words]
        chunks.append(" ".join(slice_words))
        if start + chunk_words >= len(words):
            break
    return chunks


class DocumentPipelineService:
    """Executes Ingestion -> Parsing -> Cleaning -> Chunking -> Metadata -> Embedding -> Storage."""

    def __init__(self, db: Session, embedding_provider: EmbeddingProvider) -> None:
        self.db = db
        self.embedding_provider = embedding_provider

    def ingest_document(
        self,
        *,
        user_id: uuid.UUID,
        source_type: str,
        title: str,
        raw_content: str,
        source_url: str | None = None,
        author_or_publisher: str | None = None,
        permissions_notes: str | None = None,
        extra_metadata: dict[str, Any] | None = None,
        chunk_words: int = 180,
        overlap_words: int = 30,
    ) -> PipelineIngestResult:
        if source_type not in KNOWLEDGE_SOURCE_TYPES:
            raise EchoError(
                code="INVALID_KNOWLEDGE_SOURCE",
                message=f"Unsupported knowledge source_type '{source_type}'.",
                status_code=400,
            )

        cleaned = parse_and_clean(raw_content)
        if not cleaned:
            raise EchoError(
                code="EMPTY_DOCUMENT",
                message="Document has no readable content after cleaning.",
                status_code=422,
            )

        content_hash = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:32]
        existing = self.db.scalar(
            select(Document).where(
                Document.user_id == user_id,
                Document.source_id == content_hash,
            )
        )
        if existing is not None:
            return PipelineIngestResult(
                document_id=existing.id,
                chunks_created=0,
                embeddings_created=0,
                deduplicated=True,
            )

        now = datetime.now(UTC)
        extracted_meta: dict[str, Any] = {
            "retrieved_at": now.isoformat(),
            "word_count": len(cleaned.split()),
            "char_count": len(cleaned),
            "content_hash": content_hash,
            "source_type": source_type,
            **(extra_metadata or {}),
        }

        doc = Document(
            user_id=user_id,
            source_type=source_type,
            source_url=source_url,
            source_id=content_hash,
            title=title[:512],
            author_or_publisher=author_or_publisher,
            normalized_content=cleaned,
            permissions_notes=permissions_notes,
            metadata_json=extracted_meta,
        )
        self.db.add(doc)
        self.db.flush()

        chunk_texts = chunk_with_overlap(
            cleaned, chunk_words=chunk_words, overlap_words=overlap_words
        )
        vectors = self.embedding_provider.embed_texts(chunk_texts)

        for idx, (chunk_text, vector) in enumerate(zip(chunk_texts, vectors, strict=True)):
            chunk = DocumentChunk(
                document_id=doc.id,
                chunk_index=idx,
                content=chunk_text,
                token_count=len(chunk_text.split()),
                metadata_json={
                    "source_type": source_type,
                    "source_url": source_url,
                    "title": title[:512],
                    "author_or_publisher": author_or_publisher,
                    "content_hash": hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()[:16],
                },
            )
            self.db.add(chunk)
            self.db.flush()

            emb = Embedding(
                chunk_id=chunk.id,
                model_name=self.embedding_provider.model_name,
                dimensions=self.embedding_provider.dimensions,
                vector=vector,
                metadata_json={"source_type": source_type},
            )
            self.db.add(emb)

        self.db.commit()
        return PipelineIngestResult(
            document_id=doc.id,
            chunks_created=len(chunk_texts),
            embeddings_created=len(vectors),
            deduplicated=False,
        )
