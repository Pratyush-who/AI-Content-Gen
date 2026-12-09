"""Human-approved publishing service with 8-point validation and safe reconciliation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.integrations.x.base import XClient
from app.models.content import Approval, Draft, DraftVersion, PublishingOperation
from app.services.x_integration_service import XIntegrationService


class PublishingStatus(StrEnum):
    QUEUED = "queued"
    VALIDATING = "validating"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    FAILED = "failed"
    UNKNOWN_OUTCOME = "unknown_outcome"
    CANCELLED = "cancelled"


ACTIVE_OR_FINAL_OP_STATUSES = {
    PublishingStatus.QUEUED.value,
    PublishingStatus.VALIDATING.value,
    PublishingStatus.PUBLISHING.value,
    PublishingStatus.PUBLISHED.value,
    PublishingStatus.UNKNOWN_OUTCOME.value,
}


class PublishingService:
    """Dedicated publishing service; the ONLY component permitted to call XClient.publish_post."""

    def __init__(
        self,
        *,
        db: Session,
        x_integration: XIntegrationService,
        x_client: XClient,
        max_characters: int = 280,
    ) -> None:
        self.db = db
        self.x_integration = x_integration
        self.x_client = x_client
        self.max_characters = max_characters

    def _validate_preconditions(
        self,
        *,
        draft_id: uuid.UUID,
        draft_version_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[Draft, DraftVersion, str]:
        # 1. Draft exists
        draft = self.db.get(Draft, draft_id)
        if draft is None:
            raise EchoError(
                code="DRAFT_NOT_FOUND",
                message=f"Draft {draft_id} not found.",
                status_code=404,
            )

        # 2. Exact version exists and belongs to this draft & is current
        version = self.db.get(DraftVersion, draft_version_id)
        if version is None or version.draft_id != draft.id:
            raise EchoError(
                code="DRAFT_VERSION_NOT_FOUND",
                message="Exact draft version not found for this draft.",
                status_code=404,
            )
        if draft.current_version_id != version.id:
            raise EchoError(
                code="STALE_DRAFT_VERSION",
                message="Draft has been modified; only the current version can be approved.",
                status_code=409,
            )

        # 3. Version has passed all hard gates
        failed_gates = [
            g for g in (version.hard_gate_results_json or []) if not g.get("passed", False)
        ]
        if version.is_blocked or draft.status == "blocked" or failed_gates:
            raise EchoError(
                code="HARD_GATE_BLOCKED",
                message="Draft version failed hard policy gates and cannot be published.",
                status_code=422,
                details={"failed_gates": failed_gates},
            )

        # 4 & 5. Connected X account is valid & 6. Required OAuth permissions exist
        account, access_token = self.x_integration.get_valid_access_token(user_id)
        scopes = set(account.scopes_json or [])
        if "tweet.write" not in scopes:
            raise EchoError(
                code="X_SCOPE_MISSING",
                message="Connected X account lacks required 'tweet.write' OAuth scope.",
                status_code=403,
            )

        # 7. Platform constraints
        if not version.content.strip() or len(version.content) > self.max_characters:
            raise EchoError(
                code="PLATFORM_CONSTRAINT_VIOLATION",
                message=f"Post length must be between 1 and {self.max_characters} characters.",
                status_code=422,
            )

        # 8. No duplicate active or completed publishing operation exists for this exact version
        existing_op = self.db.scalar(
            select(PublishingOperation).where(
                PublishingOperation.draft_version_id == version.id,
                PublishingOperation.status.in_(ACTIVE_OR_FINAL_OP_STATUSES),
            )
        )
        if existing_op is not None:
            raise EchoError(
                code="DUPLICATE_PUBLISHING_OPERATION",
                message="A publishing operation already exists for this draft version.",
                status_code=409,
                details={"operation_id": str(existing_op.id), "status": existing_op.status},
            )

        return draft, version, access_token

    def approve_and_create_operation(
        self,
        *,
        draft_id: uuid.UUID,
        draft_version_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[Approval, PublishingOperation, str]:
        """Validate all 8 rules and atomically create immutable Approval + PublishingOperation."""
        draft, version, access_token = self._validate_preconditions(
            draft_id=draft_id,
            draft_version_id=draft_version_id,
            user_id=user_id,
        )

        now = datetime.now(UTC)
        approval = Approval(
            draft_version_id=version.id,
            approved_by_user_id=user_id,
            approved_at=now,
            approval_action="approve_and_publish",
            metadata_json={"draft_id": str(draft.id), "version_number": version.version_number},
        )
        self.db.add(approval)
        self.db.flush()

        idempotency_key = f"idem_{draft.id}_{version.id}_{approval.id}"
        op = PublishingOperation(
            draft_version_id=version.id,
            approval_id=approval.id,
            idempotency_key=idempotency_key,
            status=PublishingStatus.QUEUED.value,
            attempt_count=0,
            is_mock=self.x_client.is_mock,
            provider_response_json={},
        )
        self.db.add(op)
        draft.status = "approved"
        self.db.commit()
        self.db.refresh(approval)
        self.db.refresh(op)
        return approval, op, access_token

    def execute_operation(
        self,
        *,
        operation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> PublishingOperation:
        """Execute a queued PublishingOperation with safe timeout -> unknown_outcome handling."""
        op = self.db.get(PublishingOperation, operation_id)
        if op is None:
            raise EchoError(
                code="PUBLISHING_OPERATION_NOT_FOUND",
                message=f"Publishing operation {operation_id} not found.",
                status_code=404,
            )

        if op.status in {
            PublishingStatus.PUBLISHED.value,
            PublishingStatus.UNKNOWN_OUTCOME.value,
            PublishingStatus.CANCELLED.value,
        }:
            raise EchoError(
                code="OPERATION_NOT_EXECUTABLE",
                message=f"Operation in state '{op.status}' cannot be executed directly.",
                status_code=409,
            )

        op.status = PublishingStatus.VALIDATING.value
        self.db.commit()

        version = self.db.get(DraftVersion, op.draft_version_id)
        approval = self.db.get(Approval, op.approval_id)
        if version is None or approval is None or approval.draft_version_id != version.id:
            op.status = PublishingStatus.FAILED.value
            op.error_message = "Missing or mismatched approval record."
            self.db.commit()
            return op

        draft = self.db.get(Draft, version.draft_id)
        _, access_token = self.x_integration.get_valid_access_token(user_id)

        op.status = PublishingStatus.PUBLISHING.value
        op.attempt_count += 1
        self.db.commit()

        try:
            result = self.x_client.publish_post(
                access_token=access_token,
                text=version.content,
            )
            op.status = PublishingStatus.PUBLISHED.value
            op.provider_post_id = result.provider_post_id
            op.is_mock = result.is_mock
            op.provider_response_json = {
                **result.raw_response,
                "provider_url": result.provider_url,
                "simulated": result.is_mock,
            }
            op.error_message = None
            if draft is not None:
                draft.status = "published"
            self.db.commit()
            self.db.refresh(op)
            return op
        except (httpx.TimeoutException, TimeoutError) as exc:
            # Never blindly retry when X may have accepted the post!
            op.status = PublishingStatus.UNKNOWN_OUTCOME.value
            op.error_message = f"Publish request timed out; reconcile before retrying: {exc}"
            op.provider_response_json = {"timeout": True, "safe_to_retry": False}
            self.db.commit()
            self.db.refresh(op)
            return op
        except Exception as exc:
            op.status = PublishingStatus.FAILED.value
            op.error_message = str(exc)
            op.provider_response_json = {"error": str(exc), "safe_to_retry": True}
            self.db.commit()
            self.db.refresh(op)
            return op

    def reconcile_unknown_outcome(
        self,
        *,
        operation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> PublishingOperation:
        """Reconcile an unknown_outcome operation against authorized X user posts."""
        op = self.db.get(PublishingOperation, operation_id)
        if op is None:
            raise EchoError(
                code="PUBLISHING_OPERATION_NOT_FOUND",
                message=f"Publishing operation {operation_id} not found.",
                status_code=404,
            )
        if op.status != PublishingStatus.UNKNOWN_OUTCOME.value:
            raise EchoError(
                code="RECONCILE_INVALID_STATE",
                message="Only 'unknown_outcome' operations can be reconciled.",
                status_code=409,
            )

        version = self.db.get(DraftVersion, op.draft_version_id)
        if version is None:
            raise EchoError(
                code="DRAFT_VERSION_NOT_FOUND",
                message="Draft version missing for operation.",
                status_code=404,
            )
        draft = self.db.get(Draft, version.draft_id)
        account, access_token = self.x_integration.get_valid_access_token(user_id)
        if not account.external_account_id:
            raise EchoError(
                code="X_ACCOUNT_ID_MISSING",
                message="Cannot reconcile without external_account_id.",
                status_code=400,
            )

        recent = self.x_client.fetch_user_posts(
            access_token=access_token,
            external_user_id=account.external_account_id,
            max_results=20,
        )
        matched = next(
            (p for p in recent if p.text.strip() == version.content.strip()),
            None,
        )
        if matched is not None:
            op.status = PublishingStatus.PUBLISHED.value
            op.provider_post_id = matched.provider_post_id
            op.is_mock = matched.is_mock
            op.error_message = None
            op.provider_response_json = {
                "reconciled": True,
                "provider_url": matched.provider_url,
                "simulated": matched.is_mock,
            }
            if draft is not None:
                draft.status = "published"
        else:
            op.status = PublishingStatus.FAILED.value
            op.error_message = "Reconciliation found no matching post on X; safe to retry."
            op.provider_response_json = {"reconciled": True, "safe_to_retry": True}

        self.db.commit()
        self.db.refresh(op)
        return op

    def list_operations(self, limit: int = 50) -> list[PublishingOperation]:
        stmt = (
            select(PublishingOperation)
            .order_by(PublishingOperation.created_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def get_operation(self, operation_id: uuid.UUID) -> PublishingOperation:
        op = self.db.get(PublishingOperation, operation_id)
        if op is None:
            raise EchoError(
                code="PUBLISHING_OPERATION_NOT_FOUND",
                message=f"Publishing operation {operation_id} not found.",
                status_code=404,
            )
        return op
