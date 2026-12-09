"""Mock X client for local development when X credentials are unavailable."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from app.integrations.x.base import (
    NormalizedXPost,
    XClient,
    XPostMetrics,
    XPublishResult,
    XUserProfile,
)


class MockXClient(XClient):
    """Clearly labeled mock adapter that never claims responses represent real X account data."""

    @property
    def is_mock(self) -> bool:
        return True

    def get_authenticated_user(self, access_token: str) -> XUserProfile:  # noqa: ARG002
        return XUserProfile(
            external_id="mock_user_001",
            handle="@echo_mock_user",
            display_name="Echo Mock Account (Not Live X)",
            is_mock=True,
        )

    def fetch_user_posts(
        self,
        *,
        access_token: str,  # noqa: ARG002
        external_user_id: str,  # noqa: ARG002
        max_results: int = 25,
    ) -> list[NormalizedXPost]:
        sample = [
            NormalizedXPost(
                provider_post_id="mock_post_1001",
                text="[MOCK] Local-first AI workflows keep durable state in PostgreSQL.",
                author_handle="@echo_mock_user",
                published_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
                metrics=XPostMetrics(
                    impressions=1200,
                    likes=42,
                    reposts=7,
                    replies=3,
                    bookmarks=None,
                ),
                media_references=[],
                source="x_api_mock",
                provider_url=None,
                is_mock=True,
            ),
            NormalizedXPost(
                provider_post_id="mock_post_1002",
                text="[MOCK] Always keep human approval before external publication.",
                author_handle="@echo_mock_user",
                published_at=datetime(2026, 12, 3, 14, 30, tzinfo=UTC),
                metrics=XPostMetrics(
                    impressions=940,
                    likes=31,
                    reposts=5,
                    replies=2,
                    bookmarks=11,
                ),
                media_references=[],
                source="x_api_mock",
                provider_url=None,
                is_mock=True,
            ),
        ]
        return sample[:max_results]

    def publish_post(
        self,
        *,
        access_token: str,  # noqa: ARG002
        text: str,  # noqa: ARG002
    ) -> XPublishResult:
        mock_id = f"mock_pub_{secrets.token_hex(6)}"
        return XPublishResult(
            provider_post_id=mock_id,
            provider_url=None,
            raw_response={"id": mock_id, "is_mock": True},
            is_mock=True,
        )
