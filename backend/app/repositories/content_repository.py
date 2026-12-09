"""Repositories for User and Draft domain models."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.content import Draft, DraftVersion
from app.models.identity import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    def __init__(self, db: Session) -> None:
        super().__init__(db, User)

    def get_by_handle(self, handle: str) -> User | None:
        stmt = select(User).where(User.handle == handle)
        return self.db.scalar(stmt)


class DraftRepository(BaseRepository[Draft]):
    def __init__(self, db: Session) -> None:
        super().__init__(db, Draft)

    def list_by_user(self, user_id: uuid.UUID, status: str | None = None) -> list[Draft]:
        stmt = select(Draft).where(Draft.user_id == user_id).order_by(Draft.updated_at.desc())
        if status is not None:
            stmt = stmt.where(Draft.status == status)
        return list(self.db.scalars(stmt).all())

    def add_version(self, draft: Draft, version: DraftVersion) -> DraftVersion:
        self.db.add(version)
        self.db.flush()
        draft.current_version_id = version.id
        self.db.flush()
        return version
