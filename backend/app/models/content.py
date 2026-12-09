"""Content, drafting, confidence evidence, approval, and publishing models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import jsonb_type

if TYPE_CHECKING:
    from app.models.identity import User


class Post(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "posts"
    __table_args__ = (
        Index("ix_posts_user_published_at", "user_id", "published_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="x")
    provider_post_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    post_type: Mapped[str] = mapped_column(String(32), nullable=False, default="insight")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="echo")
    provider_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )

    metric_snapshots: Mapped[list[PostMetricSnapshot]] = relationship(
        back_populates="post", cascade="all, delete-orphan"
    )


class PostMetricSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "post_metric_snapshots"
    __table_args__ = (
        Index("ix_post_metric_snapshots_post_captured", "post_id", "captured_at"),
    )

    post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    provider_post_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )
    availability_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )

    post: Mapped[Post] = relationship(back_populates="metric_snapshots")


class Draft(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "drafts"
    __table_args__ = (Index("ix_drafts_user_status", "user_id", "status"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    post_type: Mapped[str] = mapped_column(String(32), nullable=False, default="insight")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )

    user: Mapped[User] = relationship(back_populates="drafts")
    versions: Mapped[list[DraftVersion]] = relationship(
        back_populates="draft",
        cascade="all, delete-orphan",
        order_by="DraftVersion.version_number.desc()",
    )


class DraftVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "draft_versions"
    __table_args__ = (
        UniqueConstraint("draft_id", "version_number", name="uq_draft_version_number"),
        Index("ix_draft_versions_draft_id", "draft_id"),
    )

    draft_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("drafts.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    character_count: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    score_breakdown_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )
    hard_gate_results_json: Mapped[list[dict[str, Any]]] = mapped_column(
        jsonb_type(), nullable=False, default=list
    )
    evaluation_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="eval-rubric-v1.0"
    )
    is_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )

    draft: Mapped[Draft] = relationship(back_populates="versions")
    evidence: Mapped[list[DraftEvidence]] = relationship(
        back_populates="draft_version", cascade="all, delete-orphan"
    )
    approvals: Mapped[list[Approval]] = relationship(
        back_populates="draft_version", cascade="all, delete-orphan"
    )
    publishing_operations: Mapped[list[PublishingOperation]] = relationship(
        back_populates="draft_version", cascade="all, delete-orphan"
    )


class DraftEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "draft_evidence"
    __table_args__ = (Index("ix_draft_evidence_version", "draft_version_id"),)

    draft_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("draft_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    publisher_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    evidence_note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    draft_version: Mapped[DraftVersion] = relationship(back_populates="evidence")


class Approval(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "approvals"
    __table_args__ = (Index("ix_approvals_draft_version", "draft_version_id"),)

    draft_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("draft_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approval_action: Mapped[str] = mapped_column(
        String(64), nullable=False, default="approve_and_publish"
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )

    draft_version: Mapped[DraftVersion] = relationship(back_populates="approvals")
    publishing_operation: Mapped[PublishingOperation | None] = relationship(
        back_populates="approval", uselist=False
    )


class PublishingOperation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "publishing_operations"
    __table_args__ = (
        Index("ix_publishing_ops_status", "status"),
        Index("ix_publishing_ops_draft_version", "draft_version_id"),
    )

    draft_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("draft_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approval_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("approvals.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provider_post_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_response_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    draft_version: Mapped[DraftVersion] = relationship(
        back_populates="publishing_operations"
    )
    approval: Mapped[Approval] = relationship(back_populates="publishing_operation")
