"""Critical security invariant tests for Project Echo."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import TokenCipher
from app.integrations.x.mock_client import MockXClient
from app.integrations.x.oauth import MockXOAuthClient
from app.models import Approval, Draft, DraftVersion, IntegrationAccount, PublishingOperation, User
from app.services.publishing_service import PublishingService, PublishingStatus
from app.services.x_integration_service import XIntegrationService


def test_security_publishing_without_matching_approval_fails(
    db_session: Session,
) -> None:
    user = User(handle="sec_user", display_name="Security User")
    db_session.add(user)
    db_session.flush()

    cipher = TokenCipher("local-dev-ephemeral-key")
    account = IntegrationAccount(
        user_id=user.id,
        provider="x",
        external_account_id="42",
        account_handle="@sec_user",
        status="connected",
        scopes_json=["tweet.read", "tweet.write", "users.read"],
        encrypted_access_token=cipher.encrypt("super_secret_x_token"),
        token_expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    draft = Draft(user_id=user.id, title="Sec Draft", topic="Sec", status="pending_review")
    db_session.add_all([account, draft])
    db_session.flush()

    v1 = DraftVersion(
        draft_id=draft.id,
        version_number=1,
        content="Version 1",
        character_count=9,
        confidence_score=95.0,
        hard_gate_results_json=[{"gate": "policy", "passed": True}],
        is_blocked=False,
    )
    v2 = DraftVersion(
        draft_id=draft.id,
        version_number=2,
        content="Version 2 (modified)",
        character_count=20,
        confidence_score=95.0,
        hard_gate_results_json=[{"gate": "policy", "passed": True}],
        is_blocked=False,
    )
    db_session.add_all([v1, v2])
    db_session.flush()
    draft.current_version_id = v2.id

    # Create an approval for v1, then try to attach an operation for v2
    apr_v1 = Approval(
        draft_version_id=v1.id,
        approved_by_user_id=user.id,
        approved_at=datetime.now(UTC),
    )
    db_session.add(apr_v1)
    db_session.flush()

    forged_op = PublishingOperation(
        draft_version_id=v2.id,
        approval_id=apr_v1.id,
        idempotency_key=f"forged_{uuid.uuid4().hex}",
        status=PublishingStatus.QUEUED.value,
        attempt_count=0,
        is_mock=True,
    )
    db_session.add(forged_op)
    db_session.commit()

    x_svc = XIntegrationService(
        db=db_session,
        oauth_client=MockXOAuthClient(),
        x_client=MockXClient(),
        cipher=cipher,
    )
    pub_svc = PublishingService(db=db_session, x_integration=x_svc, x_client=MockXClient())
    result_op = pub_svc.execute_operation(operation_id=forged_op.id, user_id=user.id)
    assert result_op.status == PublishingStatus.FAILED.value
    assert "mismatched approval" in (result_op.error_message or "").lower()
    assert result_op.provider_post_id is None


def test_security_secrets_never_appear_in_api_responses(
    client: TestClient, db_session: Session
) -> None:
    user = User(handle="no_leak", display_name="No Leak")
    db_session.add(user)
    db_session.flush()

    cipher = TokenCipher("local-dev-ephemeral-key")
    secret_access = "x_secret_access_token_do_not_leak"
    secret_refresh = "x_secret_refresh_token_do_not_leak"

    account = IntegrationAccount(
        user_id=user.id,
        provider="x",
        external_account_id="42",
        account_handle="@no_leak",
        status="connected",
        scopes_json=["tweet.read", "tweet.write"],
        encrypted_access_token=cipher.encrypt(secret_access),
        encrypted_refresh_token=cipher.encrypt(secret_refresh),
    )
    db_session.add(account)
    db_session.commit()

    for path in (
        f"/api/integrations/x/status?user_id={user.id}",
        "/api/health",
        "/api/users/bootstrap",
    ):
        resp = client.get(path)
        raw_text = resp.text
        assert secret_access not in raw_text
        assert secret_refresh not in raw_text
        assert "encrypted_access_token" not in raw_text
        assert "encrypted_refresh_token" not in raw_text
