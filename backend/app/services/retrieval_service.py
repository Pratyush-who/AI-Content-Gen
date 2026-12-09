"""Hybrid retrieval service: pgvector similarity + full-text search + metadata + reranking."""

from __future__ import annotations

import math
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.embeddings import EmbeddingProvider
from app.models.knowledge import Document, DocumentChunk, Embedding


@dataclass(frozen=True)
class RetrievedChunk:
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


class Reranker(ABC):
    """Optional reranking interface applied after hybrid candidate fusion."""

    @abstractmethod
    def rerank(
        self, query: str, candidates: list[RetrievedChunk]
    ) -> list[RetrievedChunk]:
        """Return candidates sorted by reranked relevance."""


class LexicalOverlapReranker(Reranker):
    """Lightweight deterministic reranker boosting exact query phrase & term coverage."""

    def rerank(
        self, query: str, candidates: list[RetrievedChunk]
    ) -> list[RetrievedChunk]:
        q_terms = {t.strip(".,!?:;\"'()").lower() for t in query.split() if t.strip()}
        if not q_terms:
            return candidates

        q_lower = query.lower().strip()
        rescored: list[tuple[float, RetrievedChunk]] = []
        for item in candidates:
            text_lower = item.content.lower()
            title_lower = item.document_title.lower()
            c_terms = {t.strip(".,!?:;\"'()").lower() for t in text_lower.split()}
            t_terms = {t.strip(".,!?:;\"'()").lower() for t in title_lower.split()}
            coverage = len(q_terms & (c_terms | t_terms)) / len(q_terms)
            phrase_bonus = 0.25 if q_lower in text_lower or q_lower in title_lower else 0.0
            final_score = 0.6 * item.combined_score + 0.4 * coverage + phrase_bonus
            rescored.append(
                (
                    final_score,
                    RetrievedChunk(
                        chunk_id=item.chunk_id,
                        document_id=item.document_id,
                        document_title=item.document_title,
                        source_type=item.source_type,
                        source_url=item.source_url,
                        content=item.content,
                        vector_score=item.vector_score,
                        lexical_score=item.lexical_score,
                        combined_score=round(final_score, 4),
                        metadata=item.metadata,
                    ),
                )
            )
        rescored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in rescored]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return max(0.0, dot / (na * nb))


def _lexical_score(query: str, text: str) -> float:
    q_terms = [t.strip(".,!?:;\"'()").lower() for t in query.split() if t.strip()]
    if not q_terms:
        return 0.0
    c_terms = {t.strip(".,!?:;\"'()").lower() for t in text.split() if t.strip()}
    hits = sum(1 for t in q_terms if t in c_terms)
    return hits / len(q_terms)


class HybridRetrievalService:
    """Combines vector similarity, full-text search, metadata filtering, dedupe, and reranking."""

    def __init__(
        self,
        db: Session,
        embedding_provider: EmbeddingProvider,
        reranker: Reranker | None = None,
    ) -> None:
        self.db = db
        self.embedding_provider = embedding_provider
        self.reranker = reranker or LexicalOverlapReranker()

    def retrieve(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        top_k: int = 5,
        source_types: list[str] | None = None,
        exclude_source_types: list[str] | None = None,
        use_reranker: bool = False,
        dedupe_by_document: bool = True,
    ) -> list[RetrievedChunk]:
        if not query.strip():
            return []

        query_vec = self.embedding_provider.embed_texts([query])[0]
        dialect = self.db.bind.dialect.name if self.db.bind is not None else "sqlite"

        base_filters = [Document.user_id == user_id]
        if source_types:
            base_filters.append(Document.source_type.in_(source_types))
        if exclude_source_types:
            base_filters.append(Document.source_type.notin_(exclude_source_types))

        raw_candidates: list[RetrievedChunk] = []

        if dialect == "postgresql":
            vec_score_expr = (1.0 - Embedding.vector.cosine_distance(query_vec)).label(
                "vec_score"
            )
            fts_expr = func.ts_rank_cd(
                func.to_tsvector("english", DocumentChunk.content),
                func.plainto_tsquery("english", query),
            ).label("fts_score")

            stmt = (
                select(DocumentChunk, Document, vec_score_expr, fts_expr)
                .join(Document, Document.id == DocumentChunk.document_id)
                .join(Embedding, Embedding.chunk_id == DocumentChunk.id)
                .where(*base_filters)
                .order_by((0.65 * vec_score_expr + 0.35 * fts_expr).desc())
                .limit(max(top_k * 4, 20))
            )
            rows = self.db.execute(stmt).all()
            for chunk, doc, v_score, f_score in rows:
                v_val = float(v_score or 0.0)
                f_val = float(f_score or 0.0)
                combined = 0.65 * v_val + 0.35 * min(1.0, f_val)
                raw_candidates.append(
                    RetrievedChunk(
                        chunk_id=chunk.id,
                        document_id=doc.id,
                        document_title=doc.title,
                        source_type=doc.source_type,
                        source_url=doc.source_url,
                        content=chunk.content,
                        vector_score=round(v_val, 4),
                        lexical_score=round(f_val, 4),
                        combined_score=round(combined, 4),
                        metadata=dict(chunk.metadata_json or {}),
                    )
                )
        else:
            stmt = (
                select(DocumentChunk, Document, Embedding)
                .join(Document, Document.id == DocumentChunk.document_id)
                .join(Embedding, Embedding.chunk_id == DocumentChunk.id)
                .where(*base_filters)
            )
            rows = self.db.execute(stmt).all()
            for chunk, doc, emb in rows:
                v_val = _cosine_similarity(query_vec, list(emb.vector))
                f_val = _lexical_score(query, f"{doc.title} {chunk.content}")
                combined = 0.65 * v_val + 0.35 * f_val
                raw_candidates.append(
                    RetrievedChunk(
                        chunk_id=chunk.id,
                        document_id=doc.id,
                        document_title=doc.title,
                        source_type=doc.source_type,
                        source_url=doc.source_url,
                        content=chunk.content,
                        vector_score=round(v_val, 4),
                        lexical_score=round(f_val, 4),
                        combined_score=round(combined, 4),
                        metadata=dict(chunk.metadata_json or {}),
                    )
                )
            raw_candidates.sort(key=lambda c: c.combined_score, reverse=True)

        # Deduplicate by document_id and normalized content
        deduped: list[RetrievedChunk] = []
        seen_docs: set[uuid.UUID] = set()
        seen_texts: set[str] = set()
        for item in raw_candidates:
            norm_text = item.content.strip().lower()
            if norm_text in seen_texts:
                continue
            if dedupe_by_document and item.document_id in seen_docs:
                continue
            seen_texts.add(norm_text)
            seen_docs.add(item.document_id)
            deduped.append(item)

        if use_reranker and deduped:
            deduped = self.reranker.rerank(query, deduped)

        return deduped[:top_k]
