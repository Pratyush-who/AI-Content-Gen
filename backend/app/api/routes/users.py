"""Local workspace user bootstrap and settings endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.identity import User

router = APIRouter(tags=["users"])


class UserBootstrapResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    handle: str
    display_name: str


class EchoSettingsPayload(BaseModel):
    maxCharacterLimit: int = Field(default=280, ge=100, le=25000)
    requireManualApproval: bool = True
    autoRepliesEnabled: bool = False
    confidenceThresholdHint: int = Field(default=80, ge=0, le=100)
    defaultPostType: str = "insight"
    similarityBlockThreshold: float = Field(default=0.85, ge=0.5, le=1.0)
    citationRequiredForClaims: bool = True


class EchoSettingsPatch(BaseModel):
    maxCharacterLimit: int | None = Field(default=None, ge=100, le=25000)
    confidenceThresholdHint: int | None = Field(default=None, ge=0, le=100)
    defaultPostType: str | None = None
    similarityBlockThreshold: float | None = Field(default=None, ge=0.5, le=1.0)
    citationRequiredForClaims: bool | None = None


def _get_or_create_user(db: Session, user_id: uuid.UUID | None = None) -> User:
    if user_id is not None:
        existing = db.get(User, user_id)
        if existing is not None:
            return existing
    user = db.scalar(select(User).order_by(User.created_at.asc()))
    if user is None:
        user = User(
            handle="echo_creator",
            display_name="Local Echo Creator",
            preferences_json={},
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@router.get("/users/bootstrap", response_model=UserBootstrapResponse)
def get_or_create_local_user(db: Session = Depends(get_db)) -> UserBootstrapResponse:
    return UserBootstrapResponse.model_validate(_get_or_create_user(db))


@router.get("/settings", response_model=EchoSettingsPayload)
def get_settings_endpoint(
    user_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> EchoSettingsPayload:
    user = _get_or_create_user(db, user_id)
    prefs = dict(user.preferences_json or {})
    return EchoSettingsPayload(
        maxCharacterLimit=int(prefs.get("maxCharacterLimit", 280)),
        requireManualApproval=True,
        autoRepliesEnabled=False,
        confidenceThresholdHint=int(prefs.get("confidenceThresholdHint", 80)),
        defaultPostType=str(prefs.get("defaultPostType", "insight")),
        similarityBlockThreshold=float(prefs.get("similarityBlockThreshold", 0.85)),
        citationRequiredForClaims=bool(prefs.get("citationRequiredForClaims", True)),
    )


@router.patch("/settings", response_model=EchoSettingsPayload)
def update_settings_endpoint(
    body: EchoSettingsPatch,
    user_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> EchoSettingsPayload:
    user = _get_or_create_user(db, user_id)
    prefs = dict(user.preferences_json or {})
    for key, val in body.model_dump(exclude_none=True).items():
        prefs[key] = val
    prefs["requireManualApproval"] = True
    prefs["autoRepliesEnabled"] = False
    user.preferences_json = prefs
    db.commit()
    db.refresh(user)
    return get_settings_endpoint(user_id=user.id, db=db)
