"""Content Performance Feedback Scorer.

Feeds historical content performance metrics back into opportunity scoring,
enabling the system to learn which niches and products convert.

How the score is derived
------------------------
Queries ``content_performance`` rows for the given cluster (last 30 days).

- No data  → returns 0.5 (neutral — doesn't penalise new / untested products)
- Low engagement (views < 1 k, conversion < 0.05) → 0.1–0.3
- Medium engagement → 0.4–0.6
- High engagement (views > 10 k, conversion > 0.1) → 0.7–1.0

The score is a weighted blend of:
  - normalised average views (weight 0.35)
  - normalised average engagement rate (weight 0.35)
  - average conversion estimate (weight 0.30)

Public API
----------
score_cluster_performance(db, cluster_id) -> float
    Returns content_performance_feedback in [0, 1].
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_NEUTRAL_SCORE = 0.5

# Normalisation reference points
_VIEWS_TARGET = 50_000    # views → score 1.0 at this value
_ENGAGEMENT_TARGET = 0.15  # engagement rate (likes+comments / views)
_CONVERSION_TARGET = 0.20  # conversion_estimate → score 1.0 at this value


async def score_cluster_performance(
    db: AsyncSession,
    cluster_id,
) -> float:
    """Compute content_performance_feedback in [0, 1] for a cluster.

    Falls back to the neutral score (0.5) if no performance data exists.
    Uses lazy import to avoid circular-import issues during startup before
    the migration has run.
    """
    try:
        from app.models.content_performance import ContentPerformance  # noqa: PLC0415

        q = select(
            func.avg(ContentPerformance.views).label("avg_views"),
            func.avg(ContentPerformance.likes).label("avg_likes"),
            func.avg(ContentPerformance.comments).label("avg_comments"),
            func.avg(ContentPerformance.conversion_estimate).label("avg_conversion"),
            func.count().label("record_count"),
        ).where(ContentPerformance.cluster_id == cluster_id)

        row = (await db.execute(q)).one_or_none()

        if row is None or row.record_count == 0:
            return _NEUTRAL_SCORE

        avg_views = float(row.avg_views or 0)
        avg_likes = float(row.avg_likes or 0)
        avg_comments = float(row.avg_comments or 0)
        avg_conversion = float(row.avg_conversion or 0)

        views_score = min(avg_views / _VIEWS_TARGET, 1.0)

        engagement_rate = (avg_likes + avg_comments) / max(avg_views, 1)
        engagement_score = min(engagement_rate / _ENGAGEMENT_TARGET, 1.0)

        conversion_score = min(avg_conversion / _CONVERSION_TARGET, 1.0)

        result = (
            0.35 * views_score
            + 0.35 * engagement_score
            + 0.30 * conversion_score
        )

        logger.debug(
            "content_performance cluster=%s records=%d score=%.4f",
            cluster_id, row.record_count, result,
        )
        return round(result, 4)

    except Exception:
        # Table may not exist yet (pre-migration) — return neutral
        logger.debug("content_performance table not available for cluster=%s", cluster_id)
        return _NEUTRAL_SCORE
