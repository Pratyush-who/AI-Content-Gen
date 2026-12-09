"""End-to-end integration tests for Analytics, Trend Discovery, and main user journeys."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm_service import LLMConfig, LLMService, MockLLMProvider
from app.api.dependencies import get_llm_service
from app.models import IntegrationAccount, Post, PostMetricSnapshot, User
from app.services.analytics_service import AnalyticsService, RankingConfig


def test_analytics_append_only_snapshots_and_age_normalized_ranking(
    db_session: Session,
) -> None:
    user = User(handle="ana_user", display_name="Analytics User")
    db_session.add(user)
    db_session.flush()

    now = datetime.now(UTC)
    recent_post = Post(
        user_id=user.id,
        provider_post_id="p_recent",
        content="Recent insight on pgvector.",
        post_type="insight",
        published_at=now - timedelta(hours=2),
        metadata_json={"topic": "pgvector"},
    )
    older_post = Post(
        user_id=user.id,
        provider_post_id="p_older",
        content="Older note on Celery.",
        post_type="technical_note",
        published_at=now - timedelta(hours=240),
        metadata_json={"topic": "celery"},
    )
    db_session.add_all([recent_post, older_post])
    db_session.commit()

    svc = AnalyticsService(
        db_session,
        ranking_config=RankingConfig(
            impression_weight=0.4,
            engagement_weight=0.6,
            age_decay_half_life_hours=48.0,
        ),
    )

    # Append two snapshots for recent_post; historical one must never be overwritten
    svc.capture_snapshot(
        post_id=recent_post.id,
        provider_post_id="p_recent",
        metrics={"impressions": 500, "likes": 20, "reposts": 3, "replies": 1, "bookmarks": None},
    )
    svc.capture_snapshot(
        post_id=recent_post.id,
        provider_post_id="p_recent",
        metrics={"impressions": 1500, "likes": 60, "reposts": 9, "replies": 4, "bookmarks": None},
    )
    svc.capture_snapshot(
        post_id=older_post.id,
        provider_post_id="p_older",
        metrics={"impressions": None, "likes": 60, "reposts": 9, "replies": 4, "bookmarks": 10},
    )

    all_snaps = db_session.scalars(select(PostMetricSnapshot)).all()
    assert len(all_snaps) == 3

    overview = svc.get_overview(user_id=user.id)
    assert overview["summary"]["total_posts"] == 2
    assert overview["summary"]["total_impressions"] == 1500
    # Bookmarks present on older_post (10), None on recent_post -> sum of available = 10
    assert overview["summary"]["total_bookmarks"] == 10
    assert overview["summary"]["has_incomplete_metrics"] is True

    best = overview["best_posts"]
    assert best[0]["provider_post_id"] == "p_recent"
    assert "age-normalized" in best[0]["ranking_explanation"]
    assert best[0]["compatibility_warning"] is not None


def test_main_user_journey_e2e(client: TestClient, db_session: Session) -> None:
    # 1. Bootstrap local workspace user
    boot = client.get("/api/users/bootstrap")
    assert boot.status_code == 200
    user_id = boot.json()["id"]

    # Seed connected mock X account with tweet.write
    account = IntegrationAccount(
        user_id=__import__("uuid").UUID(user_id),
        provider="x",
        external_account_id="mock_42",
        account_handle="@echo_creator",
        status="connected",
        scopes_json=["tweet.read", "tweet.write", "users.read"],
        encrypted_access_token=None,
        metadata_json={"is_mock": True},
    )
    from app.core.security import TokenCipher

    account.encrypted_access_token = TokenCipher("local-dev-ephemeral-key").encrypt("mock_tok")
    db_session.add(account)
    db_session.commit()

    def e2e_responder(_s: str, _u: str, schema: dict) -> dict:
        if schema.get("title") == "ResearchOutput":
            return {
                "summary": "pgvector stores vectors inside PostgreSQL.",
                "claims": [
                    {
                        "claim": "pgvector supports ACID transactions.",
                        "verification_status": "supported",
                        "source_url": "https://github.com/pgvector/pgvector",
                        "source_title": "pgvector",
                        "evidence_note": "Official docs.",
                    }
                ],
            }
        if schema.get("title") == "WriterOutput":
            return {
                "title": "E2E pgvector Draft",
                "content": "pgvector keeps RAG embeddings inside PostgreSQL ACID transactions.",
                "audience_context": "Backend engineers",
                "used_claims": ["pgvector supports ACID transactions."],
            }
        return {}

    client.app.dependency_overrides[get_llm_service] = lambda: LLMService(  # type: ignore[attr-defined]
        provider=MockLLMProvider(e2e_responder), config=LLMConfig()
    )

    # 2. Ingest permitted document
    up = client.post(
        "/api/documents/upload",
        json={
            "user_id": user_id,
            "source_type": "research_documents",
            "title": "pgvector Official Docs",
            "content": "pgvector supports ACID transactions in PostgreSQL.",
            "source_url": "https://github.com/pgvector/pgvector",
            "author_or_publisher": "github.com",
        },
    )
    assert up.status_code == 201

    # 3. Discover trends from permitted sources
    trends = client.get(f"/api/trends?user_id={user_id}")
    assert trends.status_code == 200
    assert len(trends.json()) == 1
    assert trends.json()[0]["source_count"] == 1

    # 4. Run research on discovered topic
    res = client.post(
        "/api/research",
        json={"user_id": user_id, "query": trends.json()[0]["topic"]},
    )
    assert res.status_code == 200
    task_id = res.json()["id"]
    save_res = client.post(f"/api/research/{task_id}/save")
    assert save_res.status_code == 200
    assert save_res.json()["saved_to_knowledge_base"] is True

    # 5. Generate draft in Content Studio
    gen = client.post(
        "/api/drafts/generate",
        json={"user_id": user_id, "topic": "pgvector PostgreSQL"},
    )
    assert gen.status_code == 201
    draft_id = gen.json()["id"]
    version_id = gen.json()["current_version_id"]

    # 6. Approve & Publish (mock mode)
    pub = client.post(
        f"/api/drafts/{draft_id}/approve-and-publish",
        json={"draft_version_id": version_id, "user_id": user_id},
    )
    assert pub.status_code == 200
    assert pub.json()["operation"]["status"] == "published"
    assert pub.json()["operation"]["is_mock"] is True

    # 7. Analytics overview
    ana = client.get(f"/api/analytics/overview?user_id={user_id}")
    assert ana.status_code == 200
    assert "summary" in ana.json()
