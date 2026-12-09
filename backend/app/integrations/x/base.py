"""Abstract X client interface and provider-agnostic normalized models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class XOAuthTokens:
    access_token: str
    refresh_token: str | None
    token_type: str
    expires_in: int | None
    scopes: list[str]
    is_mock: bool = False


@dataclass(frozen=True)
class XUserProfile:
    external_id: str
    handle: str
    display_name: str
    is_mock: bool = False


@dataclass(frozen=True)
class XPostMetrics:
    """Engagement metrics where unavailable values remain None (never 0)."""

    impressions: int | None = None
    likes: int | None = None
    reposts: int | None = None
    replies: int | None = None
    bookmarks: int | None = None

    def to_metrics_dict(self) -> dict[str, int | None]:
        return {
            "impressions": self.impressions,
            "likes": self.likes,
            "reposts": self.reposts,
            "replies": self.replies,
            "bookmarks": self.bookmarks,
        }

    def to_availability_dict(self) -> dict[str, bool]:
        return {
            "impressions": self.impressions is not None,
            "likes": self.likes is not None,
            "reposts": self.reposts is not None,
            "replies": self.replies is not None,
            "bookmarks": self.bookmarks is not None,
        }


@dataclass(frozen=True)
class NormalizedXPost:
    provider_post_id: str
    text: str
    author_handle: str
    published_at: datetime | None
    metrics: XPostMetrics
    media_references: list[dict[str, Any]] = field(default_factory=list)
    source: str = "x_api"
    provider_url: str | None = None
    is_mock: bool = False


@dataclass(frozen=True)
class XPublishResult:
    provider_post_id: str
    provider_url: str | None
    raw_response: dict[str, Any]
    is_mock: bool = False


class XClient(ABC):
    """Abstract interface so Echo services and AI agents never depend on raw X JSON."""

    @property
    @abstractmethod
    def is_mock(self) -> bool:
        """Whether this adapter returns mock data rather than live X API calls."""

    @abstractmethod
    def get_authenticated_user(self, access_token: str) -> XUserProfile:
        """Fetch the authenticated X user's profile."""

    @abstractmethod
    def fetch_user_posts(
        self,
        *,
        access_token: str,
        external_user_id: str,
        max_results: int = 25,
    ) -> list[NormalizedXPost]:
        """Fetch recent posts for an authorized user."""

    @abstractmethod
    def publish_post(
        self,
        *,
        access_token: str,
        text: str,
    ) -> XPublishResult:
        """Publish a post using the authorized user context."""
