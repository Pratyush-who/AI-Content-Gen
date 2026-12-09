"""Service for importing, normalizing, and deduplicating X posts and archives."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.integrations.x.base import NormalizedXPost, XClient, XPostMetrics
from app.models.content import Post, PostMetricSnapshot
from app.models.knowledge import Document

_ARCHIVE_PREFIX_RE = re.compile(r"^\s*window\.YTD\.\w+\.part\d+\s*=\s*")


@dataclass(frozen=True)
class ImportSummary:
    imported_count: int
    skipped_duplicates: int
    source: str
    is_mock: bool


def _parse_archive_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw).astimezone(UTC)
    except Exception:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except Exception:
            return None


def _opt_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_x_archive_bytes(
    raw_bytes: bytes, *, author_handle: str = "@archive_owner"
) -> list[NormalizedXPost]:
    """Parse X data archive `tweets.js` / `tweet.js` or raw JSON export into NormalizedXPost."""
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EchoError(
            code="INVALID_ARCHIVE_ENCODING",
            message="X archive file must be UTF-8 encoded.",
            status_code=400,
        ) from exc

    cleaned = _ARCHIVE_PREFIX_RE.sub("", text, count=1).strip().rstrip(";")
    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise EchoError(
            code="INVALID_ARCHIVE_JSON",
            message="Could not parse X archive JSON payload.",
            status_code=400,
        ) from exc

    if not isinstance(items, list):
        raise EchoError(
            code="INVALID_ARCHIVE_FORMAT",
            message="Expected a list of tweet objects in X archive.",
            status_code=400,
        )

    normalized: list[NormalizedXPost] = []
    for entry in items:
        tweet = entry.get("tweet", entry) if isinstance(entry, dict) else None
        if not isinstance(tweet, dict):
            continue
        post_id = str(tweet.get("id_str") or tweet.get("id") or "").strip()
        content = str(tweet.get("full_text") or tweet.get("text") or "").strip()
        if not post_id or not content:
            continue

        ext_media = (tweet.get("extended_entities") or {}).get("media") or []
        media_refs = [
            {
                "type": m.get("type"),
                "url": m.get("media_url_https") or m.get("media_url"),
            }
            for m in ext_media
            if isinstance(m, dict)
        ]

        # Unavailable metrics (impressions, replies, bookmarks in archive) remain None.
        metrics = XPostMetrics(
            impressions=None,
            likes=_opt_int(tweet.get("favorite_count")),
            reposts=_opt_int(tweet.get("retweet_count")),
            replies=None,
            bookmarks=None,
        )

        normalized.append(
            NormalizedXPost(
                provider_post_id=post_id,
                text=content,
                author_handle=author_handle,
                published_at=_parse_archive_datetime(tweet.get("created_at")),
                metrics=metrics,
                media_references=media_refs,
                source="x_archive",
                provider_url=None,
                is_mock=False,
            )
        )
    return normalized


class XImportService:
    """Normalizes, deduplicates, and persists X posts and metric snapshots."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def import_posts(
        self, *, user_id: uuid.UUID, posts: list[NormalizedXPost]
    ) -> ImportSummary:
        if not posts:
            return ImportSummary(
                imported_count=0,
                skipped_duplicates=0,
                source="empty",
                is_mock=False,
            )

        incoming_ids = [p.provider_post_id for p in posts]
        existing_ids = set(
            self.db.scalars(
                select(Post.provider_post_id).where(
                    Post.provider_post_id.in_(incoming_ids)
                )
            ).all()
        )

        seen_in_batch: set[str] = set()
        imported_count = 0
        skipped = 0
        now = datetime.now(UTC)
        source_label = posts[0].source
        any_mock = any(p.is_mock for p in posts)

        for item in posts:
            if item.provider_post_id in existing_ids or item.provider_post_id in seen_in_batch:
                skipped += 1
                continue
            seen_in_batch.add(item.provider_post_id)

            post = Post(
                user_id=user_id,
                provider="x",
                provider_post_id=item.provider_post_id,
                content=item.text,
                post_type="imported",
                source=item.source,
                provider_url=item.provider_url,
                published_at=item.published_at,
                metadata_json={
                    "author": item.author_handle,
                    "media_references": item.media_references,
                    "imported_at": now.isoformat(),
                    "is_mock": item.is_mock,
                },
            )
            self.db.add(post)
            self.db.flush()

            snapshot = PostMetricSnapshot(
                post_id=post.id,
                provider_post_id=item.provider_post_id,
                captured_at=now,
                metrics_json=item.metrics.to_metrics_dict(),
                availability_json=item.metrics.to_availability_dict(),
            )
            self.db.add(snapshot)

            # Store normalized document for voice/prior-post RAG provenance.
            doc = Document(
                user_id=user_id,
                source_type=item.source,
                source_url=item.provider_url,
                source_id=item.provider_post_id,
                title=f"X post {item.provider_post_id}",
                author_or_publisher=item.author_handle,
                normalized_content=item.text,
                permissions_notes="Authorized user X post / own X archive",
                metadata_json={"is_mock": item.is_mock, "imported_at": now.isoformat()},
            )
            self.db.add(doc)
            imported_count += 1

        self.db.commit()
        return ImportSummary(
            imported_count=imported_count,
            skipped_duplicates=skipped,
            source=source_label,
            is_mock=any_mock,
        )

    def import_from_x_client(
        self,
        *,
        user_id: uuid.UUID,
        x_client: XClient,
        access_token: str,
        external_user_id: str,
        max_results: int = 25,
    ) -> ImportSummary:
        posts = x_client.fetch_user_posts(
            access_token=access_token,
            external_user_id=external_user_id,
            max_results=max_results,
        )
        return self.import_posts(user_id=user_id, posts=posts)
