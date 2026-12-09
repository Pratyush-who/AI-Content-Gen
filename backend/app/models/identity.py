"""User and external integration account models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import jsonb_type

if TYPE_CHECKING:
    from app.models.content import Draft
    from app.models.jobs import BackgroundJob
    from app.models.knowledge import MemoryEntry


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    handle: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    preferences_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )

    integration_accounts: Mapped[list[IntegrationAccount]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    drafts: Mapped[list[Draft]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    memory_entries: Mapped[list[MemoryEntry]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    background_jobs: Mapped[list[BackgroundJob]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class IntegrationAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "integration_accounts"
    __table_args__ = (
        Index("ix_integration_accounts_user_provider", "user_id", "provider"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # e.g. "x"
    external_account_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    account_handle: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="disconnected")
    scopes_json: Mapped[list[str]] = mapped_column(jsonb_type(), nullable=False, default=list)
    encrypted_access_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, default=dict
    )

    user: Mapped[User] = relationship(back_populates="integration_accounts")
