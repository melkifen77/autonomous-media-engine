"""Creator Replication Scorer.

Measures the creator-replication signal: how many *distinct* creators
are independently posting about the same product cluster.

This is the strongest early-viral signal. When 3+ unrelated creators
post the same product within a short window, it indicates organic
discovery momentum — not just a single viral account.

How replication is measured
---------------------------
- **Reddit**: unique ``raw_data["author"]`` values per cluster
- **TikTok**: unique ``raw_data["discovery_method"]`` + keyword combos
  (each CC hashtag / search / fallback keyword = a distinct "creator signal")
- **Google Trends / Amazon**: treated as 1 creator signal per source
  (platform-level, not creator-level)

Scoring formula
---------------
``replication_score = min(unique_creator_signals / TARGET, 1.0)``

TARGET = 5  →  5+ distinct creator signals = 1.0

Cross-platform multiplier: if 2+ distinct platforms have the cluster,
score is multiplied by 1.2 (capped at 1.0). TikTok+Reddit is the
most meaningful combination since both are creator-driven.

Public API
----------
score_cluster_replication(db, cluster_id, product_signal_ids) -> float
    Returns ``creator_replication_score`` in [0, 1].
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.signal import RawSignal, SignalSource

logger = logging.getLogger(__name__)

_TARGET_CREATORS = 5
_CROSS_PLATFORM_BONUS = 1.2


async def score_cluster_replication(
    db: AsyncSession,
    cluster_id,
    product_signal_ids: set,
) -> float:
    """Compute creator_replication_score in [0, 1] for a cluster.

    Counts unique creator-level signals (Reddit authors, TikTok discovery
    keywords, platform-level signals for Amazon/Google) and normalises to
    a score where 5+ distinct creators = 1.0.
    """
    if not product_signal_ids:
        return 0.0

    q = select(
        RawSignal.source,
        RawSignal.raw_data,
        RawSignal.signal_type,
    ).where(RawSignal.id.in_(product_signal_ids))

    rows = (await db.execute(q)).all()
    if not rows:
        return 0.0

    creator_signals: set[str] = set()
    active_sources: set[SignalSource] = set()

    for source, raw_data, signal_type in rows:
        active_sources.add(source)
        rd = raw_data or {}

        if source == SignalSource.REDDIT:
            author = rd.get("author", "").strip()
            if author and author not in ("", "[deleted]", "AutoModerator"):
                creator_signals.add(f"reddit:{author}")
            elif rd.get("permalink"):
                # Fall back to post URL as unique post signal
                creator_signals.add(f"reddit_post:{rd['permalink']}")

        elif source == SignalSource.TIKTOK:
            method = rd.get("discovery_method", "")
            keyword = rd.get("keyword", rd.get("product_name", ""))
            if method and keyword:
                creator_signals.add(f"tiktok:{method}:{keyword[:40]}")
            elif keyword:
                creator_signals.add(f"tiktok:any:{keyword[:40]}")

        elif source == SignalSource.GOOGLE_TRENDS:
            # Platform-level signal: one entry per unique query
            query = rd.get("query", rd.get("keyword", ""))
            if query:
                creator_signals.add(f"google:{query[:40]}")

        elif source == SignalSource.AMAZON:
            keyword = rd.get("keyword", rd.get("title", ""))
            if keyword:
                creator_signals.add(f"amazon:{keyword[:40]}")

    unique_count = len(creator_signals)
    if unique_count == 0:
        return 0.0

    base_score = min(unique_count / _TARGET_CREATORS, 1.0)

    # Cross-platform bonus: TikTok + Reddit together is the gold standard
    # for organic viral potential. Any 2+ platforms get the bonus.
    if len(active_sources) >= 2:
        base_score = min(base_score * _CROSS_PLATFORM_BONUS, 1.0)

    # Extra bonus for the TikTok+Reddit combination specifically
    if SignalSource.TIKTOK in active_sources and SignalSource.REDDIT in active_sources:
        base_score = min(base_score * 1.1, 1.0)

    result = round(base_score, 4)
    logger.debug(
        "replication cluster=%s unique_creators=%d active_sources=%d score=%.4f",
        cluster_id, unique_count, len(active_sources), result,
    )
    return result
