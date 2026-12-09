"""Tests for human-approved publishing, 8-point validation, and unknown_outcome reconciliation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.core.security import TokenCipher
from app.integrations.x.mock_client import MockXClient
from app.integrations.x.oauth import MockXOAuthClient
from app.integrations.x.official_client import OfficialXClient
from app.models import Draft, DraftVersion, IntegrationAccount, User
from app.services.publishing_service import PublishingService, PublishingStatus
from app.services.x_integration_service import XIntegrationService


def _seed_user_and_x(
    db: Session,
    *,
    scopes: list[str] | None = None,
    connected: bool = True,
) -> tuple[User, XIntegrationService]:
    user = User(handle=f"pub_{uuid.uuid4().hex[:6]}", display_name="Publisher User")
    db.add(user)
    db.flush()

    cipher = TokenCipher("local-dev-ephemeral-key")
    if connected:
        default_scopes = ["tweet.read", "tweet.write", "users.read"]
        account = IntegrationAccount(
            user_id=user.id,
            provider="x",
            external_account_id="42",
            account_handle="@pub_user",
            status="connected",
            scopes_json=scopes if scopes is not None else default_scopes,
            encrypted_access_token=cipher.encrypt("tok_123"),
            token_expires_at=datetime.now(UTC) + timedelta(hours=1),
            metadata_json={"is_mock": False},
        )
        db.add(account)
    db.commit()

    x_svc = XIntegrationService(
        db=db,
        oauth_client=MockXOAuthClient(),
        x_client=MockXClient(),
        cipher=cipher,
    )
    return user, x_svc


def _seed_draft(
    db: Session,
    user: User,
    *,
    content: str = "Valid concise post about local-first AI.",
    is_blocked: bool = False,
) -> tuple[Draft, DraftVersion]:
    draft = Draft(
        user_id=user.id,
        title="Test Draft",
        topic="AI",
        status="blocked" if is_blocked else "pending_review",
    )
    db.add(draft)
    db.flush()

    version = DraftVersion(
        draft_id=draft.id,
        version_number=1,
        content=content,
        character_count=len(content),
        confidence_score=92.0,
        hard_gate_results_json=[
            {
                "gate": "policy",
                "passed": not is_blocked,
                "reason": "Blocked" if is_blocked else None,
            }
        ],
        is_blocked=is_blocked,
    )
    db.add(version)
    db.flush()
    draft.current_version_id = version.id
    db.commit()
    return draft, version


def test_pre_publish_8_validations(db_session: Session) -> None:
    user, x_svc = _seed_user_and_x(db_session, scopes=["tweet.read"])
    draft, version = _seed_draft(db_session, user)
    pub_svc = PublishingService(db=db_session, x_integration=x_svc, x_client=MockXClient())

    # Missing tweet.write scope -> 403
    with pytest.raises(EchoError) as exc:
        pub_svc.approve_and_create_operation(
            draft_id=draft.id, draft_version_id=version.id, user_id=user.id
        )
    assert exc.value.code == "X_SCOPE_MISSING"
    assert exc.value.status_code == 403

    # Blocked hard gate -> 422 even with confidence_score=92
    user2, x_svc2 = _seed_user_and_x(db_session)
    blocked_draft, blocked_ver = _seed_draft(db_session, user2, is_blocked=True)
    pub_svc2 = PublishingService(db=db_session, x_integration=x_svc2, x_client=MockXClient())
    with pytest.raises(EchoError) as exc2:
        pub_svc2.approve_and_create_operation(
            draft_id=blocked_draft.id, draft_version_id=blocked_ver.id, user_id=user2.id
        )
    assert exc2.value.code == "HARD_GATE_BLOCKED"

    # Stale version cannot be approved after edit
    valid_draft, v1 = _seed_draft(db_session, user2)
    v2 = DraftVersion(
        draft_id=valid_draft.id,
        version_number=2,
        content="Edited version 2",
        character_count=16,
        confidence_score=90.0,
        hard_gate_results_json=[{"gate": "policy", "passed": True}],
        is_blocked=False,
    )
    db_session.add(v2)
    db_session.flush()
    valid_draft.current_version_id = v2.id
    db_session.commit()

    with pytest.raises(EchoError) as exc3:
        pub_svc2.approve_and_create_operation(
            draft_id=valid_draft.id, draft_version_id=v1.id, user_id=user2.id
        )
    assert exc3.value.code == "STALE_DRAFT_VERSION"
    assert exc3.value.status_code == 409


def test_official_x_publish_and_duplicate_protection(db_session: Session) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/2/tweets":
            return httpx.Response(201, json={"data": {"id": "1866000001234"}})
        return httpx.Response(404)

    user, x_svc = _seed_user_and_x(db_session)
    draft, version = _seed_draft(db_session, user)
    official_client = OfficialXClient(transport=httpx.MockTransport(handler))
    pub_svc = PublishingService(
        db=db_session, x_integration=x_svc, x_client=official_client
    )

    approval, op, _ = pub_svc.approve_and_create_operation(
        draft_id=draft.id, draft_version_id=version.id, user_id=user.id
    )
    assert approval.draft_version_id == version.id

    executed = pub_svc.execute_operation(operation_id=op.id, user_id=user.id)
    assert executed.status == PublishingStatus.PUBLISHED.value
    assert executed.provider_post_id == "1866000001234"
    assert executed.is_mock is False

    # Duplicate publish attempt for same version is blocked with 409
    with pytest.raises(EchoError) as exc:
        pub_svc.approve_and_create_operation(
            draft_id=draft.id, draft_version_id=version.id, user_id=user.id
        )
    assert exc.value.code == "DUPLICATE_PUBLISHING_OPERATION"
    assert exc.value.status_code == 409


def test_timeout_sets_unknown_outcome_and_reconciles_safely(db_session: Session) -> None:
    content = "Reconcile timeout safely without duplicate posts."
    found_on_x = {"value": True}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/2/tweets":
            raise httpx.ReadTimeout("Simulated socket timeout after X accepted")
        if request.method == "GET" and request.url.path == "/2/users/42/tweets":
            if found_on_x["value"]:
                return httpx.Response(
                    200,
                    json={
                        "data": [{"id": "1866999888", "text": content}],
                        "includes": {"users": [{"id": "42", "username": "pub_user"}]},
                    },
                )
            return httpx.Response(200, json={"data": []})
        return httpx.Response(404)

    user, x_svc = _seed_user_and_x(db_session)
    draft, version = _seed_draft(db_session, user, content=content)
    official_client = OfficialXClient(transport=httpx.MockTransport(handler))
    pub_svc = PublishingService(
        db=db_session, x_integration=x_svc, x_client=official_client
    )

    _, op, _ = pub_svc.approve_and_create_operation(
        draft_id=draft.id, draft_version_id=version.id, user_id=user.id
    )
    timed_out_op = pub_svc.execute_operation(operation_id=op.id, user_id=user.id)
    assert timed_out_op.status == PublishingStatus.UNKNOWN_OUTCOME.value
    assert timed_out_op.provider_response_json["safe_to_retry"] is False

    # Reconcile finds the post on X and marks published without re-posting
    reconciled = pub_svc.reconcile_unknown_outcome(operation_id=op.id, user_id=user.id)
    assert reconciled.status == PublishingStatus.PUBLISHED.value
    assert reconciled.provider_post_id == "1866999888"


def test_publishing_api_routes_with_mock_adapter(
    client: TestClient, db_session: Session
) -> None:
    user, _ = _seed_user_and_x(db_session, scopes=["tweet.read", "tweet.write", "users.read"])
    draft, version = _seed_draft(db_session, user)

    resp = client.post(
        f"/api/drafts/{draft.id}/approve-and-publish",
        json={"draft_version_id": str(version.id), "user_id": str(user.id)},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["operation"]["status"] == PublishingStatus.PUBLISHED.value
    assert body["operation"]["is_mock"] is True
    assert body["operation"]["provider_response_json"]["simulated"] is True

    op_id = body["operation"]["id"]
    poll_resp = client.get(f"/api/publishing-operations/{op_id}")
    assert poll_resp.status_code == 200
    assert poll_resp.json()["id"] == op_id

    hist_resp = client.get("/api/publishing-operations")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) == 1
