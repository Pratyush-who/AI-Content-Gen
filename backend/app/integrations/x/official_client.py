"""Official X API v2 client adapter implementing the abstract XClient interface."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from app.core.errors import EchoError
from app.integrations.x.base import (
    NormalizedXPost,
    XClient,
    XPostMetrics,
    XPublishResult,
    XUserProfile,
)


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class OfficialXClient(XClient):
    """Calls official X API v2 endpoints using an authorized user OAuth 2.0 token."""

    def __init__(
        self,
        *,
        api_base_url: str = "https://api.x.com/2",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.api_base_url = api_base_url.rstrip("/")
        self._transport = transport

    @property
    def is_mock(self) -> bool:
        return False

    def _client(self, access_token: str) -> httpx.Client:
        return httpx.Client(
            timeout=15.0,
            transport=self._transport,
            headers={"Authorization": f"Bearer {access_token}"},
        )

    def get_authenticated_user(self, access_token: str) -> XUserProfile:
        with self._client(access_token) as client:
            resp = client.get(f"{self.api_base_url}/users/me")
        if resp.status_code >= 400:
            raise EchoError(
                code="X_API_USER_FETCH_FAILED",
                message=f"Failed to fetch authenticated X user ({resp.status_code}).",
                status_code=502,
            )
        data = resp.json().get("data", {})
        return XUserProfile(
            external_id=str(data["id"]),
            handle=f"@{data['username']}",
            display_name=str(data.get("name", data["username"])),
            is_mock=False,
        )

    def fetch_user_posts(
        self,
        *,
        access_token: str,
        external_user_id: str,
        max_results: int = 25,
    ) -> list[NormalizedXPost]:
        params = {
            "max_results": max(5, min(100, max_results)),
            "tweet.fields": "created_at,public_metrics,attachments,author_id",
            "expansions": "attachments.media_keys,author_id",
            "media.fields": "url,preview_image_url,type",
            "user.fields": "username",
        }
        with self._client(access_token) as client:
            resp = client.get(
                f"{self.api_base_url}/users/{external_user_id}/tweets",
                params=params,
            )
        if resp.status_code >= 400:
            raise EchoError(
                code="X_API_TWEETS_FETCH_FAILED",
                message=f"Failed to import posts from X API ({resp.status_code}).",
                status_code=502,
            )

        body: dict[str, Any] = resp.json()
        includes = body.get("includes", {})
        media_by_key = {m["media_key"]: m for m in includes.get("media", []) if "media_key" in m}
        users_by_id = {u["id"]: u for u in includes.get("users", []) if "id" in u}

        results: list[NormalizedXPost] = []
        for item in body.get("data", []):
            pm = item.get("public_metrics") or {}
            metrics = XPostMetrics(
                impressions=pm.get("impression_count"),
                likes=pm.get("like_count"),
                reposts=pm.get("retweet_count"),
                replies=pm.get("reply_count"),
                bookmarks=pm.get("bookmark_count"),
            )
            media_keys = (item.get("attachments") or {}).get("media_keys") or []
            media_refs = [media_by_key[k] for k in media_keys if k in media_by_key]
            author_obj = users_by_id.get(item.get("author_id"), {})
            username = author_obj.get("username", "unknown")

            results.append(
                NormalizedXPost(
                    provider_post_id=str(item["id"]),
                    text=str(item["text"]),
                    author_handle=f"@{username}",
                    published_at=_parse_iso_dt(item.get("created_at")),
                    metrics=metrics,
                    media_references=media_refs,
                    source="x_api",
                    provider_url=f"https://x.com/{username}/status/{item['id']}"
                    if username != "unknown"
                    else None,
                    is_mock=False,
                )
            )
        return results

    def publish_post(
        self,
        *,
        access_token: str,
        text: str,
    ) -> XPublishResult:
        with self._client(access_token) as client:
            resp = client.post(
                f"{self.api_base_url}/tweets",
                json={"text": text},
            )
        if resp.status_code >= 400:
            raise EchoError(
                code="X_API_PUBLISH_FAILED",
                message=f"X API publish failed ({resp.status_code}).",
                status_code=502,
            )
        body = resp.json()
        post_id = str(body["data"]["id"])
        return XPublishResult(
            provider_post_id=post_id,
            provider_url=f"https://x.com/i/web/status/{post_id}",
            raw_response=body,
            is_mock=False,
        )
