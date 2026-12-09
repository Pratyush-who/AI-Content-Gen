"""Official X API v2 OAuth 2.0 PKCE flow and token lifecycle client."""

from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from app.core.errors import EchoError
from app.integrations.x.base import XOAuthTokens

DEFAULT_X_SCOPES = ["tweet.read", "tweet.write", "users.read", "offline.access"]


@dataclass(frozen=True)
class PKCEChallenge:
    state: str
    code_verifier: str
    code_challenge: str
    authorization_url: str


def generate_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


class XOAuthClient:
    """Handles X OAuth 2.0 PKCE authorization, token exchange, refresh, and revocation."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str = "",
        redirect_uri: str,
        api_base_url: str = "https://api.x.com/2",
        authorize_url: str = "https://x.com/i/oauth2/authorize",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.api_base_url = api_base_url.rstrip("/")
        self.authorize_url = authorize_url
        self._transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=15.0, transport=self._transport)

    def _auth_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if self.client_secret:
            raw = f"{self.client_id}:{self.client_secret}".encode()
            encoded = base64.b64encode(raw).decode("ascii")
            headers["Authorization"] = f"Basic {encoded}"
        return headers

    def build_authorization_url(
        self, scopes: list[str] | None = None
    ) -> PKCEChallenge:
        if not self.client_id:
            raise EchoError(
                code="X_CLIENT_ID_MISSING",
                message="X_CLIENT_ID is not configured.",
                status_code=400,
            )
        state = secrets.token_urlsafe(24)
        verifier, challenge = generate_pkce_pair()
        scope_str = " ".join(scopes or DEFAULT_X_SCOPES)
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": scope_str,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        url = f"{self.authorize_url}?{urlencode(params)}"
        return PKCEChallenge(
            state=state,
            code_verifier=verifier,
            code_challenge=challenge,
            authorization_url=url,
        )

    def exchange_code(self, *, code: str, code_verifier: str) -> XOAuthTokens:
        data = {
            "code": code,
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "code_verifier": code_verifier,
        }
        with self._client() as client:
            resp = client.post(
                f"{self.api_base_url}/oauth2/token",
                data=data,
                headers=self._auth_headers(),
            )
        if resp.status_code >= 400:
            raise EchoError(
                code="X_OAUTH_EXCHANGE_FAILED",
                message=f"X OAuth token exchange failed ({resp.status_code}).",
                status_code=502,
            )
        payload = resp.json()
        return XOAuthTokens(
            access_token=payload["access_token"],
            refresh_token=payload.get("refresh_token"),
            token_type=payload.get("token_type", "bearer"),
            expires_in=payload.get("expires_in"),
            scopes=str(payload.get("scope", "")).split(),
            is_mock=False,
        )

    def refresh_access_token(self, *, refresh_token: str) -> XOAuthTokens:
        data = {
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
            "client_id": self.client_id,
        }
        with self._client() as client:
            resp = client.post(
                f"{self.api_base_url}/oauth2/token",
                data=data,
                headers=self._auth_headers(),
            )
        if resp.status_code >= 400:
            raise EchoError(
                code="X_OAUTH_REFRESH_FAILED",
                message=f"X OAuth token refresh failed ({resp.status_code}).",
                status_code=502,
            )
        payload = resp.json()
        return XOAuthTokens(
            access_token=payload["access_token"],
            refresh_token=payload.get("refresh_token", refresh_token),
            token_type=payload.get("token_type", "bearer"),
            expires_in=payload.get("expires_in"),
            scopes=str(payload.get("scope", "")).split(),
            is_mock=False,
        )

    def revoke_token(self, *, token: str, token_type_hint: str = "refresh_token") -> None:
        data = {
            "token": token,
            "token_type_hint": token_type_hint,
        }
        if not self.client_secret:
            data["client_id"] = self.client_id
        with self._client() as client:
            resp = client.post(
                f"{self.api_base_url}/oauth2/revoke",
                data=data,
                headers=self._auth_headers(),
            )
        if resp.status_code >= 400:
            raise EchoError(
                code="X_OAUTH_REVOKE_FAILED",
                message=f"X OAuth token revocation failed ({resp.status_code}).",
                status_code=502,
            )


class MockXOAuthClient:
    """Local-development mock OAuth helper when X credentials are unavailable."""

    def build_authorization_url(
        self, scopes: list[str] | None = None
    ) -> PKCEChallenge:
        verifier, challenge = generate_pkce_pair()
        state = f"mock_state_{secrets.token_hex(6)}"
        scope_q = "+".join(scopes or DEFAULT_X_SCOPES)
        return PKCEChallenge(
            state=state,
            code_verifier=verifier,
            code_challenge=challenge,
            authorization_url=f"mock://x-oauth/authorize?state={state}&scope={scope_q}",
        )

    def exchange_code(self, *, code: str, code_verifier: str) -> XOAuthTokens:  # noqa: ARG002
        return XOAuthTokens(
            access_token=f"mock_access_{secrets.token_hex(8)}",
            refresh_token=f"mock_refresh_{secrets.token_hex(8)}",
            token_type="bearer",
            expires_in=7200,
            scopes=DEFAULT_X_SCOPES,
            is_mock=True,
        )

    def refresh_access_token(self, *, refresh_token: str) -> XOAuthTokens:  # noqa: ARG002
        return XOAuthTokens(
            access_token=f"mock_access_refreshed_{secrets.token_hex(8)}",
            refresh_token=f"mock_refresh_{secrets.token_hex(8)}",
            token_type="bearer",
            expires_in=7200,
            scopes=DEFAULT_X_SCOPES,
            is_mock=True,
        )

    def revoke_token(self, *, token: str, token_type_hint: str = "refresh_token") -> None:  # noqa: ARG002
        return None
