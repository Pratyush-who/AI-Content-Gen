"""Structured MemoryService separate from RAG, with user approval/rejection controls."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.models.knowledge import MemoryEntry

MEMORY_CATEGORIES = frozenset(
    {
        "writing_style",
        "tone_preferences",
        "technical_interests",
        "active_projects",
        "user_approved_facts",
        "content_preferences",
        "rejected_writing_patterns",
    }
)


class MemoryService:
    """Manages persistent structured user memory with explicit user review for proposals."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _validate_category(category: str) -> None:
        if category not in MEMORY_CATEGORIES:
            raise EchoError(
                code="INVALID_MEMORY_CATEGORY",
                message=f"Unsupported memory category '{category}'.",
                status_code=400,
            )

    def list_entries(
        self,
        *,
        user_id: uuid.UUID,
        category: str | None = None,
        review_status: str | None = None,
    ) -> list[MemoryEntry]:
        stmt = (
            select(MemoryEntry)
            .where(MemoryEntry.user_id == user_id)
            .order_by(MemoryEntry.updated_at.desc())
        )
        if category is not None:
            self._validate_category(category)
            stmt = stmt.where(MemoryEntry.category == category)
        entries = list(self.db.scalars(stmt).all())
        if review_status is not None:
            entries = [
                e
                for e in entries
                if (e.metadata_json or {}).get("review_status") == review_status
            ]
        return entries

    def create_entry(
        self,
        *,
        user_id: uuid.UUID,
        category: str,
        title: str,
        content: str,
        source: str = "user",
        proposed: bool = False,
    ) -> MemoryEntry:
        self._validate_category(category)
        review_status = "pending_review" if proposed else "approved"
        entry = MemoryEntry(
            user_id=user_id,
            category=category,
            title=title.strip(),
            content=content.strip(),
            source=source,
            is_active=not proposed,
            metadata_json={"review_status": review_status},
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def get_entry(self, entry_id: uuid.UUID) -> MemoryEntry:
        entry = self.db.get(MemoryEntry, entry_id)
        if entry is None:
            raise EchoError(
                code="MEMORY_ENTRY_NOT_FOUND",
                message=f"Memory entry {entry_id} not found.",
                status_code=404,
            )
        return entry

    def update_entry(
        self,
        entry_id: uuid.UUID,
        *,
        category: str | None = None,
        title: str | None = None,
        content: str | None = None,
    ) -> MemoryEntry:
        entry = self.get_entry(entry_id)
        if category is not None:
            self._validate_category(category)
            entry.category = category
        if title is not None:
            entry.title = title.strip()
        if content is not None:
            entry.content = content.strip()
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def approve_entry(self, entry_id: uuid.UUID) -> MemoryEntry:
        entry = self.get_entry(entry_id)
        entry.is_active = True
        meta = dict(entry.metadata_json or {})
        meta["review_status"] = "approved"
        entry.metadata_json = meta
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def reject_entry(self, entry_id: uuid.UUID) -> MemoryEntry:
        entry = self.get_entry(entry_id)
        entry.is_active = False
        meta = dict(entry.metadata_json or {})
        meta["review_status"] = "rejected"
        entry.metadata_json = meta
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def delete_entry(self, entry_id: uuid.UUID) -> None:
        entry = self.get_entry(entry_id)
        self.db.delete(entry)
        self.db.commit()

    def get_writer_context(self, user_id: uuid.UUID) -> dict[str, Any]:
        """Return only user-approved memory entries grouped for WriterAgent."""
        stmt = select(MemoryEntry).where(
            MemoryEntry.user_id == user_id,
            MemoryEntry.is_active.is_(True),
        )
        active = list(self.db.scalars(stmt).all())
        grouped: dict[str, list[str]] = {cat: [] for cat in MEMORY_CATEGORIES}
        for entry in active:
            if entry.category in grouped:
                grouped[entry.category].append(f"{entry.title}: {entry.content}")
        return grouped
