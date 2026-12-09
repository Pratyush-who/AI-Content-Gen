"""Integration tests for X OAuth, Official/Mock X clients, archive import, and source ingestion."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import TokenCipher
from app.integrations.x.mock_client import MockXClient
from app.integrations.x.oauth import XOAuthClient
from app.integrations.x.official_client import OfficialXClient
from app.models import Document, DocumentChunk, Post, PostMetricSnapshot, User
from app.services.ingestion_service import SourceIngestionService
from app.services.x_import_service import XImportService, parse_x_archive_bytes
from app.services.x_integration_service import XIntegrationService


def test_official_x_oauth_and_client_with_mock_transport(db_session: Session) -> None:
    revoked_tokens: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/2/oauth2/token":
            body = request.content.decode("utf-8")
            if "grant_type=refresh_token" in body:
                return httpx.Response(
                    200,
                    json={
                        "access_token": "refreshed_access_tok",
                        "refresh_token": "refreshed_refresh_tok",
                        "token_type": "bearer",
                        "expires_in": 7200,
                        "scope": "tweet.read tweet.write users.read offline.access",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "access_token": "initial_access_tok",
                    "refresh_token": "initial_refresh_tok",
                    "token_type": "bearer",
                    "expires_in": 7200,
                    "scope": "tweet.read tweet.write users.read offline.access",
                },
            )
        if request.url.path == "/2/oauth2/revoke":
            revoked_tokens.append(request.content.decode("utf-8"))
            return httpx.Response(200, json={"revoked": True})
        if request.url.path == "/2/users/me":
            return httpx.Response(
                200,
                json={"data": {"id": "42", "username": "echo_dev", "name": "Echo Dev"}},
            )
        if request.url.path == "/2/users/42/tweets":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "9001",
                            "text": "Postgres + pgvector keeps RAG simple.",
                            "created_at": "2026-12-08T12:00:00Z",
                            "author_id": "42",
                            "public_metrics": {
                                "like_count": 15,
                                "retweet_count": 3,
                                "reply_count": 1,
                                # impression_count and bookmark_count intentionally omitted
                            },
                        }
                    ],
                    "includes": {"users": [{"id": "42", "username": "echo_dev"}]},
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    cipher = TokenCipher("test-encryption-passphrase")
    oauth = XOAuthClient(
        client_id="cid_123",
        client_secret="csec_456",
        redirect_uri="http://localhost:8000/api/integrations/x/callback",
        transport=transport,
    )
    x_client = OfficialXClient(transport=transport)
    service = XIntegrationService(
        db=db_session,
        oauth_client=oauth,
        x_client=x_client,
        cipher=cipher,
    )

    user = User(handle="pratyush", display_name="Pratyush")
    db_session.add(user)
    db_session.commit()

    challenge = service.start_connect(user_id=user.id)
    assert "https://x.com/i/oauth2/authorize" in challenge.authorization_url

    account = service.complete_callback(
        user_id=user.id,
        code="auth_code_xyz",
        state=challenge.state,
    )
    assert account.status == "connected"
    assert account.account_handle == "@echo_dev"
    assert account.encrypted_access_token != "initial_access_tok"
    assert cipher.decrypt(account.encrypted_access_token) == "initial_access_tok"

    # Force expiry to verify automatic refresh
    account.token_expires_at = datetime.now(UTC) - timedelta(seconds=10)
    db_session.commit()
    _, valid_token = service.get_valid_access_token(user.id)
    assert valid_token == "refreshed_access_tok"

    # Import posts through abstract XClient & verify unavailable metrics remain None
    summary = XImportService(db_session).import_from_x_client(
        user_id=user.id,
        x_client=x_client,
        access_token=valid_token,
        external_user_id="42",
    )
    assert summary.imported_count == 1
    assert summary.is_mock is False

    snapshot = db_session.scalar(select(PostMetricSnapshot))
    assert snapshot is not None
    assert snapshot.metrics_json["likes"] == 15
    assert snapshot.metrics_json["impressions"] is None
    assert snapshot.availability_json["impressions"] is False

    # Disconnect & revoke
    disconnected = service.disconnect(user.id)
    assert disconnected.status == "disconnected"
    assert disconnected.encrypted_access_token is None
    assert len(revoked_tokens) == 1


def test_x_archive_parser_and_deduplication(db_session: Session) -> None:
    user = User(handle="archiver", display_name="Archiver")
    db_session.add(user)
    db_session.commit()

    archive_js = (
        "window.YTD.tweets.part0 = "
        + json.dumps(
            [
                {
                    "tweet": {
                        "id_str": "111222333",
                        "full_text": "First archived post about FastAPI.",
                        "created_at": "Tue Dec 08 10:00:00 +0000 2026",
                        "favorite_count": "12",
                        "retweet_count": "4",
                    }
                },
                {
                    "tweet": {
                        "id_str": "111222333",
                        "full_text": "Duplicate in same file.",
                        "created_at": "Tue Dec 08 10:00:00 +0000 2026",
                    }
                },
            ]
        )
    ).encode("utf-8")

    posts = parse_x_archive_bytes(archive_js, author_handle="@archiver")
    assert len(posts) == 2
    assert posts[0].metrics.impressions is None
    assert posts[0].metrics.likes == 12

    importer = XImportService(db_session)
    first = importer.import_posts(user_id=user.id, posts=posts)
    assert first.imported_count == 1
    assert first.skipped_duplicates == 1

    # Re-importing the same archive skips all existing records
    second = importer.import_posts(user_id=user.id, posts=posts)
    assert second.imported_count == 0
    assert second.skipped_duplicates == 2
    assert len(db_session.scalars(select(Post)).all()) == 1


def test_source_ingestion_url_rss_and_text(db_session: Session) -> None:
    user = User(handle="researcher", display_name="Researcher")
    db_session.add(user)
    db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://example.com/release":
            return httpx.Response(
                200,
                text=(
                    "<html><head><title>Echo Release</title></head>"
                    "<body><p>pgvector 0.8 released.</p></body></html>"
                ),
            )
        if str(request.url) == "https://example.com/feed.xml":
            return httpx.Response(
                200,
                text=(
                    "<rss><channel><item>"
                    "<title>Item One</title>"
                    "<link>https://example.com/item-1</link>"
                    "<description>Summary of item one.</description>"
                    "<pubDate>Mon, 08 Dec 2026 09:00:00 GMT</pubDate>"
                    "</item></channel></rss>"
                ),
            )
        return httpx.Response(404)

    service = SourceIngestionService(db_session, transport=httpx.MockTransport(handler))

    url_res = service.ingest_url(
        user_id=user.id,
        url="https://example.com/release",
        source_type="announcement",
    )
    assert url_res.documents_created == 1

    # Duplicate URL skipped
    dup_res = service.ingest_url(user_id=user.id, url="https://example.com/release")
    assert dup_res.documents_created == 0
    assert dup_res.skipped_duplicates == 1

    rss_res = service.ingest_rss_feed(
        user_id=user.id, feed_url="https://example.com/feed.xml"
    )
    assert rss_res.documents_created == 1

    text_res = service.ingest_pasted_text(
        user_id=user.id,
        title="Manual Note",
        content="Human-gated publishing prevents accidental posts.",
    )
    assert text_res.documents_created == 1

    docs = db_session.scalars(select(Document)).all()
    chunks = db_session.scalars(select(DocumentChunk)).all()
    assert len(docs) == 3
    assert len(chunks) >= 3
    assert all("retrieved_at" in d.metadata_json for d in docs)


def test_mock_integration_and_import_api_routes(
    client: TestClient, db_session: Session
) -> None:
    user = User(handle="api_user", display_name="API User")
    db_session.add(user)
    db_session.commit()

    # Mock client clearly marks is_mock=True
    assert MockXClient().is_mock is True

    start_resp = client.post(f"/api/integrations/x/connect?user_id={user.id}")
    assert start_resp.status_code == 200
    state = start_resp.json()["state"]
    assert start_resp.json()["is_mock"] is True

    cb_resp = client.post(
        f"/api/integrations/x/callback?user_id={user.id}",
        json={"code": "mock_code", "state": state},
    )
    assert cb_resp.status_code == 200
    assert cb_resp.json()["connected"] is True
    assert cb_resp.json()["is_mock"] is True

    import_resp = client.post(f"/api/imports/x-posts?user_id={user.id}")
    assert import_resp.status_code == 200
    assert import_resp.json()["imported_count"] == 2
    assert import_resp.json()["is_mock"] is True

    disc_resp = client.post(f"/api/integrations/x/disconnect?user_id={user.id}")
    assert disc_resp.status_code == 200
    assert disc_resp.json()["connected"] is False
