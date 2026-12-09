"""Analytics service with append-only metric snapshots and age-normalized post ranking."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.content import Draft, Post, PostMetricSnapshot


@dataclass(frozen=True)
class RankingConfig:
    impression_weight: float = 0.40
    engagement_weight: float = 0.60
    age_decay_half_life_hours: float = 72.0


def _opt_sum(values: list[int | None]) -> int | None:
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _compute_engagement_rate(
    impressions: int | None,
    likes: int | None,
    reposts: int | None,
    replies: int | None,
) -> float | None:
    if impressions is None or impressions <= 0:
        return None
    parts = [v for v in (likes, reposts, replies) if v is not None]
    if not parts:
        return None
    return round((sum(parts) / impressions) * 100.0, 2)


class AnalyticsService:
    """Computes account analytics while preserving unavailable metrics as None."""

    def __init__(
        self,
        db: Session,
        ranking_config: RankingConfig | None = None,
    ) -> None:
        self.db = db
        self.ranking_config = ranking_config or RankingConfig()

    def capture_snapshot(
        self,
        *,
        post_id: uuid.UUID,
        provider_post_id: str,
        metrics: dict[str, int | None],
    ) -> PostMetricSnapshot:
        """Append a new historical snapshot without ever overwriting prior observations."""
        availability = {k: (v is not None) for k, v in metrics.items()}
        snap = PostMetricSnapshot(
            post_id=post_id,
            provider_post_id=provider_post_id,
            captured_at=datetime.now(UTC),
            metrics_json=metrics,
            availability_json=availability,
        )
        self.db.add(snap)
        self.db.commit()
        self.db.refresh(snap)
        return snap

    def get_overview(self, *, user_id: uuid.UUID) -> dict[str, Any]:
        posts = list(
            self.db.scalars(
                select(Post)
                .where(Post.user_id == user_id)
                .order_by(Post.published_at.desc(), Post.created_at.desc())
            ).all()
        )
        drafts = list(
            self.db.scalars(select(Draft).where(Draft.user_id == user_id)).all()
        )
        topic_by_content = {
            v.content.strip(): d.topic
            for d in drafts
            for v in d.versions
        }

        all_snapshots = list(
            self.db.scalars(
                select(PostMetricSnapshot)
                .join(Post, Post.id == PostMetricSnapshot.post_id)
                .where(Post.user_id == user_id)
                .order_by(PostMetricSnapshot.captured_at.asc())
            ).all()
        )

        # Latest snapshot per post for current totals & ranking
        latest_by_post: dict[uuid.UUID, PostMetricSnapshot] = {}
        for snap in all_snapshots:
            latest_by_post[snap.post_id] = snap

        impressions_list: list[int | None] = []
        likes_list: list[int | None] = []
        reposts_list: list[int | None] = []
        replies_list: list[int | None] = []
        bookmarks_list: list[int | None] = []
        eng_rates: list[float] = []

        post_rows: list[dict[str, Any]] = []
        by_type: dict[str, dict[str, Any]] = {}
        by_topic: dict[str, dict[str, Any]] = {}
        now = datetime.now(UTC)

        has_incomplete_metrics = False

        for post in posts:
            snap = latest_by_post.get(post.id)
            m = snap.metrics_json if snap else {}
            imp = m.get("impressions")
            lik = m.get("likes")
            rep = m.get("reposts")
            rpl = m.get("replies")
            bmk = m.get("bookmarks")
            eng_rate = _compute_engagement_rate(imp, lik, rep, rpl)

            if imp is None or bmk is None:
                has_incomplete_metrics = True

            impressions_list.append(imp)
            likes_list.append(lik)
            reposts_list.append(rep)
            replies_list.append(rpl)
            bookmarks_list.append(bmk)
            if eng_rate is not None:
                eng_rates.append(eng_rate)

            pub_dt = post.published_at or post.created_at
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=UTC)
            age_hours = max(1.0, (now - pub_dt).total_seconds() / 3600.0)
            age_factor = 1.0 / (1.0 + (age_hours / self.ranking_config.age_decay_half_life_hours))

            eng_total = sum(v for v in (lik, rep, rpl, bmk) if v is not None)
            raw_score = (
                self.ranking_config.impression_weight * (imp or 0) * 0.01
                + self.ranking_config.engagement_weight * eng_total
            )
            rank_score = round(raw_score * age_factor, 2)

            topic = (
                (post.metadata_json or {}).get("topic")
                or topic_by_content.get(post.content.strip())
                or "general"
            )

            row = {
                "post_id": str(post.id),
                "provider_post_id": post.provider_post_id,
                "post_excerpt": post.content[:140],
                "post_type": post.post_type,
                "topic": topic,
                "published_at": pub_dt.isoformat(),
                "captured_at": snap.captured_at.isoformat() if snap else None,
                "impressions": imp,
                "likes": lik,
                "reposts": rep,
                "replies": rpl,
                "bookmarks": bmk,
                "engagement_rate": eng_rate,
                "rank_score": rank_score,
                "ranking_explanation": (
                    f"{self.ranking_config.impression_weight:.0%} impressions + "
                    f"{self.ranking_config.engagement_weight:.0%} engagements, "
                    f"age-normalized ({round(age_hours, 1)}h)"
                ),
                "compatibility_warning": (
                    "Some metrics unavailable (null); direct comparison may be partial."
                    if imp is None or bmk is None
                    else None
                ),
            }
            post_rows.append(row)

            # Aggregate by post_type
            t_bucket = by_type.setdefault(
                post.post_type,
                {
                    "post_type": post.post_type,
                    "post_count": 0,
                    "impressions_vals": [],
                    "likes_vals": [],
                },
            )
            t_bucket["post_count"] += 1
            t_bucket["impressions_vals"].append(imp)
            t_bucket["likes_vals"].append(lik)

            # Aggregate by topic
            top_bucket = by_topic.setdefault(
                topic,
                {"topic": topic, "post_count": 0, "impressions_vals": [], "likes_vals": []},
            )
            top_bucket["post_count"] += 1
            top_bucket["impressions_vals"].append(imp)
            top_bucket["likes_vals"].append(lik)

        best_posts = sorted(post_rows, key=lambda r: r["rank_score"], reverse=True)[:5]

        def _opt_avg(vals: list[int | None]) -> float | None:
            present = [x for x in vals if x is not None]
            return round(sum(present) / len(present), 1) if present else None

        post_type_comparisons = [
            {
                "post_type": k,
                "post_count": v["post_count"],
                "avg_impressions": _opt_avg(v["impressions_vals"]),
                "total_likes": _opt_sum(v["likes_vals"]),
            }
            for k, v in by_type.items()
        ]

        topic_performance = [
            {
                "topic": k,
                "post_count": v["post_count"],
                "total_impressions": _opt_sum(v["impressions_vals"]),
                "total_likes": _opt_sum(v["likes_vals"]),
            }
            for k, v in by_topic.items()
        ]

        # Historical snapshots & performance over time
        post_lookup = {p.id: p for p in posts}
        historical_snapshots = []
        for s in all_snapshots:
            p = post_lookup.get(s.post_id)
            pub_ts = (p.published_at or p.created_at) if p is not None else s.captured_at
            historical_snapshots.append(
                {
                    "id": str(s.id),
                    "provider_post_id": s.provider_post_id,
                    "post_excerpt": p.content[:100] if p is not None else "",
                    "post_type": p.post_type if p is not None else "unknown",
                    "published_at": pub_ts.isoformat(),
                    "captured_at": s.captured_at.isoformat(),
                    "impressions": s.metrics_json.get("impressions"),
                    "likes": s.metrics_json.get("likes"),
                    "reposts": s.metrics_json.get("reposts"),
                    "replies": s.metrics_json.get("replies"),
                    "bookmarks": s.metrics_json.get("bookmarks"),
                    "engagement_rate": _compute_engagement_rate(
                        s.metrics_json.get("impressions"),
                        s.metrics_json.get("likes"),
                        s.metrics_json.get("reposts"),
                        s.metrics_json.get("replies"),
                    ),
                }
            )

        trend_points = [
            {
                "date": s.captured_at.strftime("%b %d %H:%M"),
                "impressions": s.metrics_json.get("impressions"),
                "engagements": sum(
                    v
                    for v in (
                        s.metrics_json.get("likes"),
                        s.metrics_json.get("reposts"),
                        s.metrics_json.get("replies"),
                    )
                    if v is not None
                )
                if any(
                    s.metrics_json.get(k) is not None for k in ("likes", "reposts", "replies")
                )
                else None,
            }
            for s in all_snapshots
        ]

        return {
            "summary": {
                "total_posts": len(posts),
                "total_impressions": _opt_sum(impressions_list),
                "total_likes": _opt_sum(likes_list),
                "total_reposts": _opt_sum(reposts_list),
                "total_replies": _opt_sum(replies_list),
                "total_bookmarks": _opt_sum(bookmarks_list),
                "average_engagement_rate": (
                    round(sum(eng_rates) / len(eng_rates), 2) if eng_rates else None
                ),
                "has_incomplete_metrics": has_incomplete_metrics,
            },
            "best_posts": best_posts,
            "recent_posts": post_rows[:10],
            "post_type_comparisons": post_type_comparisons,
            "topic_performance": topic_performance,
            "historical_snapshots": historical_snapshots,
            "performance_over_time": trend_points,
        }
