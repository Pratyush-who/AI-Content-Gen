"""Service for X OAuth 2.0 connection, encrypted token storage, refresh, and revocation."""

from __future__ import annotations

import contextlib
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.core.security import TokenCipher
from app.integrations.x.base import XClient
from app.integrations.x.oauth import MockXOAuthClient, PKCEChallenge, XOAuthClient
from app.models.identity import IntegrationAccount


class XIntegrationService:
    """Manages X OAuth lifecycle and encrypted IntegrationAccount persistence."""

    def __init__(
        self,
        *,
        db: Session,
        oauth_client: XOAuthClient | MockXOAuthClient,
        x_client: XClient,
        cipher: TokenCipher,
    ) -> None:
        self.db = db
        self.oauth_client = oauth_client
        self.x_client = x_client
        self.cipher = cipher

    def get_account(self, user_id: uuid.UUID) -> IntegrationAccount | None:
        stmt = select(IntegrationAccount).where(
            IntegrationAccount.user_id == user_id,
            IntegrationAccount.provider == "x",
        )
        return self.db.scalar(stmt)

    def _get_or_create_account(self, user_id: uuid.UUID) -> IntegrationAccount:
        account = self.get_account(user_id)
        if account is None:
            account = IntegrationAccount(
                user_id=user_id,
                provider="x",
                status="disconnected",
                scopes_json=[],
                metadata_json={},
            )
            self.db.add(account)
            self.db.flush()
        return account

    def start_connect(
        self, *, user_id: uuid.UUID, scopes: list[str] | None = None
    ) -> PKCEChallenge:
        challenge = self.oauth_client.build_authorization_url(scopes=scopes)
        account = self._get_or_create_account(user_id)
        meta = dict(account.metadata_json or {})
        meta["pending_oauth_state"] = challenge.state
        meta["pending_code_verifier"] = self.cipher.encrypt(challenge.code_verifier)
        meta["is_mock"] = self.x_client.is_mock
        account.metadata_json = meta
        self.db.commit()
        return challenge

    def complete_callback(
        self, *, user_id: uuid.UUID, code: str, state: str
    ) -> IntegrationAccount:
        account = self.get_account(user_id)
        if account is None:
            raise EchoError(
                code="X_OAUTH_STATE_MISSING",
                message="No pending X OAuth flow found for this user.",
                status_code=400,
            )
        meta = dict(account.metadata_json or {})
        if meta.get("pending_oauth_state") != state:
            raise EchoError(
                code="X_OAUTH_STATE_MISMATCH",
                message="OAuth state verification failed.",
                status_code=400,
            )

        encrypted_verifier = meta.get("pending_code_verifier")
        if not encrypted_verifier:
            raise EchoError(
                code="X_OAUTH_VERIFIER_MISSING",
                message="Missing PKCE code verifier for OAuth callback.",
                status_code=400,
            )
        code_verifier = self.cipher.decrypt(str(encrypted_verifier))

        tokens = self.oauth_client.exchange_code(code=code, code_verifier=code_verifier)
        profile = self.x_client.get_authenticated_user(tokens.access_token)

        account.external_account_id = profile.external_id
        account.account_handle = profile.handle
        account.status = "connected"
        account.scopes_json = tokens.scopes
        account.encrypted_access_token = self.cipher.encrypt(tokens.access_token)
        account.encrypted_refresh_token = (
            self.cipher.encrypt(tokens.refresh_token) if tokens.refresh_token else None
        )
        account.token_expires_at = (
            datetime.now(UTC) + timedelta(seconds=tokens.expires_in)
            if tokens.expires_in
            else None
        )

        meta.pop("pending_oauth_state", None)
        meta.pop("pending_code_verifier", None)
        meta["is_mock"] = tokens.is_mock or profile.is_mock
        meta["display_name"] = profile.display_name
        account.metadata_json = meta
        self.db.commit()
        self.db.refresh(account)
        return account

    def get_valid_access_token(self, user_id: uuid.UUID) -> tuple[IntegrationAccount, str]:
        account = self.get_account(user_id)
        if account is None or account.status != "connected" or not account.encrypted_access_token:
            raise EchoError(
                code="X_NOT_CONNECTED",
                message="X integration is not connected.",
                status_code=400,
            )

        now = datetime.now(UTC)
        expires_at = account.token_expires_at
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at <= now + timedelta(seconds=60):
                if not account.encrypted_refresh_token:
                    raise EchoError(
                        code="X_TOKEN_EXPIRED",
                        message="X access token expired and no refresh token is available.",
                        status_code=401,
                    )
                refresh_tok = self.cipher.decrypt(account.encrypted_refresh_token)
                new_tokens = self.oauth_client.refresh_access_token(
                    refresh_token=refresh_tok
                )
                account.encrypted_access_token = self.cipher.encrypt(new_tokens.access_token)
                if new_tokens.refresh_token:
                    account.encrypted_refresh_token = self.cipher.encrypt(
                        new_tokens.refresh_token
                    )
                account.token_expires_at = (
                    now + timedelta(seconds=new_tokens.expires_in)
                    if new_tokens.expires_in
                    else None
                )
                self.db.commit()

        return account, self.cipher.decrypt(account.encrypted_access_token)

    def disconnect(self, user_id: uuid.UUID) -> IntegrationAccount:
        account = self._get_or_create_account(user_id)
        token_to_revoke: str | None = None
        token_hint = "refresh_token"
        if account.encrypted_refresh_token:
            token_to_revoke = self.cipher.decrypt(account.encrypted_refresh_token)
        elif account.encrypted_access_token:
            token_to_revoke = self.cipher.decrypt(account.encrypted_access_token)
            token_hint = "access_token"

        if token_to_revoke:
            with contextlib.suppress(EchoError):
                self.oauth_client.revoke_token(
                    token=token_to_revoke, token_type_hint=token_hint
                )

        account.status = "disconnected"
        account.encrypted_access_token = None
        account.encrypted_refresh_token = None
        account.token_expires_at = None
        account.scopes_json = []
        self.db.commit()
        self.db.refresh(account)
        return account
